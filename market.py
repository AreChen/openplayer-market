"""Offline builder. Inputs are reviewed release descriptors, never executable code."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from ranking import rank

OFFICIAL = 'AreChen/openplayer-plugins'
LANGS = 'en zhCn zhHant ja ko es ptBr fr de'.split()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(test, msg):
    if not test:
        raise ValueError(msg)


def validate(entry, source):
    manifest = json.loads(entry['manifest'])
    repo = manifest['repository']
    require(re.fullmatch(r'[\w-]+/[\w.-]+', source, re.ASCII) and
            source == f"{repo['owner']}/{repo['name']}", 'Source mismatch')
    require(re.fullmatch(r'[a-z][a-z0-9.-]{2,127}', manifest['id']), 'Bad ID')
    require(not manifest['id'].startswith('dev.openplayer.') or source == OFFICIAL, 'Reserved ID')
    require(entry['digest'] == 'sha256:' + digest(entry['manifest'].encode()), 'Manifest changed')
    require(len(entry['manifest'].encode()) <= 65536 and manifest['apiVersion'] == 3, 'Unsupported manifest')
    require(entry['tag'] == 'v' + manifest['version'] and re.fullmatch(r'v\d+\.\d+\.\d+', entry['tag']), 'Not stable')
    require(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*\.opplugin\.json', repo['manifest']), 'Bad filename')
    require(re.fullmatch(r'[A-Za-z0-9_-]+/[A-Za-z0-9_-][A-Za-z0-9._-]*', source), 'Invalid repo')
    require(len(entry.get('serviceModules',{}))<=4,'Too many service modules')
    for asset in [entry.get('module'), entry.get('skill'), *entry.get('serviceModules', {}).values()]:
        if asset:
            require(re.fullmatch(r'[\w.-]+', asset['name'], re.ASCII) and 0 < asset['size'] <= 128 << 20
                    and re.fullmatch(r'sha256:[a-f0-9]{64}', asset['digest']), 'Bad asset')
    require(set(entry) <= {'tag','manifest','digest','module','serviceModules','skill'},'Unknown release field')
    stem=repo['manifest'].removesuffix('.opplugin.json')
    runtime=manifest.get('runtime')
    ext={'service':'exe','wasm':'wasm','native':'dll','theme':'optheme'}
    module=entry.get('module')
    require(not runtime or runtime in ext,'Unsupported runtime')
    require(bool(module)==bool(runtime and (runtime!='service' or 'windows-x64' in (manifest.get('platforms') or ['windows-x64']))),'Missing or unexpected module')
    if module:
        require(module['name']==f'{stem}.{ext[runtime]}','Module name mismatch')
    variants=entry.get('serviceModules',{})
    require(set(variants)==(set(manifest.get('platforms',[]))-{'windows-x64'} if runtime=='service' else set()),'Platform variants mismatch')
    for platform,asset in variants.items():
        require(asset['name']==f'{stem}.{platform}','Service module mismatch')
    require(bool(entry.get('skill'))==bool(manifest.get('ai',{}).get('supported')),'Skill mismatch')
    if entry.get('skill'):
        require(entry['skill']['name']==stem+'.SKILL.md' and entry['skill']['size']<=65536,'Bad Skill')
    if manifest.get('runtime') == 'theme':
        require(not manifest.get('permissions') and not entry.get('skill'), 'Themes must be data only')
    require(len(encode(entry)) < 500*1024, 'Entry too large')
    return manifest


def check_preview(data):
    from PIL import Image
    import io
    require(len(data) <= 512*1024, 'Oversized preview')
    with Image.open(io.BytesIO(data), formats=['PNG', 'WEBP']) as image:
        require(image.width <= 1920 and image.height <= 1200 and not getattr(image, 'is_animated', False),
                'Invalid preview dimensions')
        image.load()


def tags(m):
    perms = set(m.get('permissions', []))
    labels = ['ai'] if m.get('ai', {}).get('supported') else []
    for key, group in [('video', {'neuralRendering','frameGeneration'}), ('stream',{'openStream'}),
                       ('subtitles',{'subtitleRead','subtitleWrite','subtitleStyle'}), ('capture',{'capture','export'})]:
        if perms & group:
            labels.append(key)
    return labels or ['tools']


def publish(out, data):
    key = digest(data)
    (out / key).write_bytes(data)
    return key


def build(descriptors, out, stats, today):
    out.mkdir(parents=True, exist_ok=True)
    rows, seen, revoked = [], set(), []
    for spec in descriptors:
        entry, source = spec['entry'], spec['source']
        m = validate(entry, source)
        pid = m['id']
        require(pid not in seen, 'Duplicate ID')
        seen.add(pid)
        state = spec.get('state', 'active')
        require(state in ('active','deprecated','delisted','revoked'), 'Unknown state')
        if state == 'revoked':
            revoked.append(pid)
        require(dt.date.fromisoformat(spec['listed'])<=today,'Invalid first listing date')
        if state in ('delisted', 'revoked'):
            continue
        kind = spec.get('kind', 'plugin')
        require(kind in ('plugin','complete','colors','icons','mixed')
                and (kind == 'plugin') == (m.get('runtime') != 'theme'), 'Bad category')
        require(spec.get('license') and len(spec['license']) < 80, 'Missing license')
        require(m.get('description', {}).get('en') and m['name'].get('en'), 'Provide a name and description')
        if source != OFFICIAL:
            require(source.lower()!=OFFICIAL.lower(), 'Reserved publisher')
            require(re.fullmatch('[0-9a-f]{40}',spec.get('commit','')), 'Pin reviewed source commit')
        images = spec.get('previews', [])
        require(len(images) <= 6, 'Too many images')
        for key in images:
            require(re.fullmatch('[a-f0-9]{64}', key), 'Bad image hash')
            image = out / key
            require(image.stat().st_size <= 512*1024 and digest(image.read_bytes()) == key, 'Bad image')
            check_preview(image.read_bytes())
        detail = publish(out, encode(dict(schema=5, source=source, entries=[entry])))
        rows.append(dict(id=pid, source=source, version=m['version'], kind=kind, state=state,
                         listed=spec['listed'], tags=tags(m), license=spec['license'], detail=detail, previews=images,
                         platforms=m.get('platforms', []), author=m.get('author',''), runtime=m.get('runtime',''),
                         minimum=m.get('minimumHostVersion','0.0.0'), name=m['name'], description=m['description']))
    require(0 < len(rows) <= 50000, 'Invalid catalog size')
    return paginate(out, rows, revoked, stats, today)


def paginate(out, rows, revoked, stats, today):
    ranked = rank(rows, stats, today)
    pages = []
    for i in range(0, len(rows), 96):
        page = ranked[i:i+96]
        refs = {}
        for lang in LANGS:
            texts = [[r[k].get(lang) or r[k]['en'] for k in ('name','description')] for r in page]
            data = encode(texts)
            require(len(data) <= 512*1024, 'Translation page too large')
            refs[lang] = publish(out, data)
        data = encode([{k:v for k,v in row.items() if k not in ('name','description')} for row in page])
        require(len(data) <= 512*1024, 'Page too large')
        pages.append(dict(rows=publish(out, data), locales=refs))
    return dict(schema=6, pages=pages, revoked=sorted(revoked))


def sign(root, out, key, channel, serial, now):
    require(channel in ('stable','testing') and serial > 0,'Invalid publication')
    payload = encode(dict(root, channel=channel, serial=serial, expires=now+14*86400))
    packet = encode(dict(payload=payload.decode(), signature=key.sign(payload).hex()))
    require(len(packet) <= 1024*1024, 'Root too large')
    (out / f'{channel}.json').write_bytes(packet)


def promote(out, public, expected, now):
    return checked_root(out, public, 'testing', now, expected)


def checked_root(out, public, channel, now, expected=None):
    raw = (out/f'{channel}.json').read_bytes()
    if expected is not None:
        require(digest(raw) == expected, 'Testing changed since approval')
    obj = json.loads(raw)
    public.verify(bytes.fromhex(obj['signature']), obj['payload'].encode())
    root = json.loads(obj['payload'])
    require(root['channel'] == channel and root['expires'] > now, 'Invalid or expired release')
    for page in root['pages']:
        def checked(key):
            require(re.fullmatch('[0-9a-f]{64}', key), 'Bad key')
            data = (out / key).read_bytes()
            require(digest(data) == key, 'Content changed')
            return data
        for key in page['locales'].values():
            checked(key)
        for row in json.loads(checked(page['rows'])):
            for key in [row['detail'], *row['previews']]:
                checked(key)
    return root


def refresh_stable(out, public, now, stats):
    """Reorder only authenticated stable rows. Never consume testing or entries here."""
    root = checked_root(out, public, 'stable', now)
    require(now > root['serial'], 'Clock did not advance')
    rows = []
    for page in root['pages']:
        group = json.loads((out/page['rows']).read_bytes())
        texts = {lang:json.loads((out/page['locales'][lang]).read_bytes()) for lang in LANGS}
        for i, row in enumerate(group):
            row['name'] = {lang:texts[lang][i][0] for lang in LANGS}
            row['description'] = {lang:texts[lang][i][1] for lang in LANGS}
            rows.append(row)
    today = dt.datetime.fromtimestamp(now, dt.timezone.utc).date()
    return paginate(out, rows, root['revoked'], stats, today)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('out', type=Path)
    p.add_argument('--official', type=Path)
    p.add_argument('--stats', type=Path)
    p.add_argument('--community', type=Path)
    p.add_argument('--preview-map', type=Path)
    p.add_argument('--promote', help='Approved SHA-256 of testing.json')
    p.add_argument('--serial', type=int)
    p.add_argument('--fixture', action='store_true')
    args = p.parse_args()
    today = dt.datetime.now(dt.timezone.utc)
    now = int(today.timestamp())
    dest = args.out
    if args.promote:
        require(not args.fixture, 'Fixtures cannot promote')
        root = promote(dest, Ed25519PublicKey.from_public_bytes(bytes.fromhex(os.environ['TESTING_PUBLIC'])), args.promote, now)
    else:
        descriptors = []
        if args.official:
            snap = json.loads(args.official.read_bytes())
            require(snap['source'] == OFFICIAL, 'Wrong upstream')
            images = json.loads(args.preview_map.read_bytes()) if args.preview_map else {}
            for entry in snap['entries']:
                m = json.loads(entry['manifest'])
                slug = m['id'].split('.')[-1]
                kind = 'icons' if slug in ('rounded','outline') else 'complete' if m.get('runtime') == 'theme' else 'plugin'
                descriptors.append(dict(source=OFFICIAL, entry=entry, listed=today.date().isoformat(),
                                        license='MIT', kind=kind, previews=images.get(m['id'], [])))
        if args.community:
            descriptors.extend(json.loads(f.read_bytes()) for f in sorted(args.community.glob('*.json')))
        stats = json.loads(args.stats.read_bytes()) if args.stats else {}
        root = build(descriptors, dest, stats, today.date())
    channel = 'stable' if args.promote else 'testing'
    key = Ed25519PrivateKey.generate() if args.fixture else Ed25519PrivateKey.from_private_bytes(
        bytes.fromhex(os.environ[channel.upper()+'_SIGNING_SEED']))
    sign(root, dest, key, channel, args.serial or now, now)
    print(channel, 'public', key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex(),
          'snapshot', digest((dest/f'{channel}.json').read_bytes()))
