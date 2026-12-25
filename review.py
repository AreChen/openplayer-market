"""Run from a trusted checkout. Treat all submission files and release bytes as data."""
import argparse
import datetime as dt
import json
import re
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from market import OFFICIAL, build, check_preview, digest, require, validate


def get(url, limit):
    parts = urlsplit(url)
    require(parts.scheme == 'https' and parts.netloc in ('api.github.com', 'github.com'), 'Bad host')
    with urlopen(Request(url, headers={'User-Agent':'OpenPlayer-market-review'}), timeout=40) as r:
        require(urlsplit(r.url).scheme == 'https', 'Unsafe redirect')
        body = r.read(limit + 1)
    require(len(body) <= limit, 'Asset too large')
    return body


def release(source, tag, name, size, sha):
    require(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', name), 'Bad release name')
    body = get(f'https://github.com/{source}/releases/download/{tag}/{name}', size)
    require(len(body) == size and digest(body) == sha, 'Release mismatch')
    return body


def load(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 192*1024, 'Expected small regular descriptor')
    spec = json.loads(path.read_bytes())
    m = validate(spec['entry'], spec['source'])
    require(path.name == m['id'] + '.json', 'Filename mismatch')
    return spec, m


def check(path, previous, stage, fetch):
    spec, m = load(path)
    src, entry = spec['source'], spec['entry']
    require(src.lower() != OFFICIAL.lower() and not m['id'].startswith('dev.openplayer.'), 'Reserved publisher')
    require(spec.get('state','active') == 'active', 'Lifecycle changes require maintainer review')
    require(dt.date.fromisoformat(spec['listed']) <= dt.datetime.now(dt.timezone.utc).date(), 'Future date')
    require(re.fullmatch(r'[A-Za-z0-9.+()-]+(?: [A-Za-z0-9.+()-]+)*', spec['license']), 'Expected license identifier')
    if previous.exists():
        old, before = load(previous)
        require(old['source'] == src and old['listed'] == spec['listed'], 'Source or first publication changed')
        require(old.get('state','active') == 'active', 'Cannot restore withdrawn package')
        require(tuple(map(int,m['version'].split('.'))) > tuple(map(int,before['version'].split('.'))), 'Increase version')
    require(re.fullmatch('[0-9a-f]{40}',spec.get('commit','')), 'Pin reviewed source commit')
    repo = m['repository']
    name = repo['manifest']
    require(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*\.opplugin\.json', name), 'Bad manifest name')
    require(set(entry) <= {'manifest','tag','digest','module','skill','serviceModules'}, 'Unknown field')
    require(len(spec.get('previews',[]))<=6, 'Too many previews')
    require(all(re.fullmatch('[0-9a-f]{64}', k) for k in spec.get('previews',[])), 'Bad preview key')
    if fetch:
        tag = entry['tag']
        commit = json.loads(get(f'https://api.github.com/repos/{src}/commits/{tag}',4<<20))
        require(commit['sha'] == spec['commit'], 'Release tag differs from reviewed revision')
        data = json.loads(get(f'https://api.github.com/repos/{src}/releases/tags/{tag}',4<<20))
        require(data['tag_name']==tag and not data['prerelease'] and not data['draft'], 'Not a stable release')
        if not previous.exists():
            require(data['published_at'][:10] == spec['listed'], 'Use first stable release UTC date')
        text = entry['manifest'].encode()
        (stage/name).write_bytes(release(src,tag,name,len(text),digest(text)))
        assets = [entry.get('module'), entry.get('skill'), *entry.get('serviceModules',{}).values()]
        require(len(assets)<=8 and sum(a['size'] for a in assets if a) <= 256 << 20, 'Submission too large')
        for a in filter(None, assets):
            body = release(src,tag,a['name'],a['size'],a['digest'][7:])
            target = stage/a['name']
            require(not target.exists(), 'Duplicate release file')
            target.write_bytes(body)
        for key in spec.get('previews',[]):
            data = get(f'https://github.com/{src}/releases/download/{tag}/{key}',512*1024)
            require(digest(data)==key,'Preview changed')
            check_preview(data)
            (stage/key).write_bytes(data)
    with tempfile.TemporaryDirectory() as tmp:
        if not fetch and spec.get('previews'):
            spec = dict(spec,previews=[])
        build([spec],stage if fetch else Path(tmp),{},dt.date.today())
    level = 3 if m.get('runtime') in ('native','service') else 2 if m.get('permissions') or entry.get('skill') else 1
    print(m['id'],m['version'],'review level',level)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('candidate',type=Path)
    p.add_argument('baseline',type=Path)
    p.add_argument('stage',type=Path)
    p.add_argument('--fetch',action='store_true')
    args=p.parse_args()
    require(args.candidate.is_dir() and not args.candidate.is_symlink(),'Invalid directory')
    for path in args.candidate.iterdir():
        require(path.is_file() and not path.is_symlink() and
                (path.suffix=='.json' or path.name=='.gitkeep') and
                path.stat().st_size <= 192*1024, 'Unexpected submission file')
    changes = 0
    for path in sorted(args.candidate.glob('*.json')):
        old=args.baseline/path.name
        require(not path.is_symlink(),'Invalid descriptor')
        if old.exists() and old.read_bytes()==path.read_bytes():
            continue
        changes += 1
        require(changes<=5,'Split large submissions')
        target=args.stage/str(changes)
        target.mkdir(parents=True)
        check(path,old,target,args.fetch)
    require(all((args.candidate/p.name).is_file() for p in args.baseline.glob('*.json')), 'Do not delete identifiers')
    require(changes,'No submission')
