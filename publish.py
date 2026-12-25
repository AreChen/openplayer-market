"""Prepare a new Pages tree. Input records are reviewed files on protected main."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
from market import build, refresh_stable, digest, require, promote, sign, Ed25519PrivateKey, Ed25519PublicKey
from review import load, get
from stats import collect


def prune(out):
    keep=set()
    def read(key):
        require(len(key)==64 and all(c in '0123456789abcdef' for c in key),'Bad key')
        data=(out/key).read_bytes()
        require(digest(data)==key,'Corrupt object')
        keep.add(key)
        return data
    for channel in ('testing','stable'):
        path=out/f'{channel}.json'
        if path.exists():
            keep.add(path.name)
            root=json.loads(json.loads(path.read_bytes())['payload'])
            for page in root['pages']:
                for key in page['locales'].values():
                    read(key)
                for row in json.loads(read(page['rows'])):
                    read(row['detail'])
                    for key in row['previews']:
                        read(key)
    for path in out.iterdir():
        require(path.is_file() and not path.is_symlink(),'Unexpected directory')
        if path.name not in keep:
            path.unlink()


def prepare(directory, out, history, today):
    specs=[]
    for path in sorted(directory.glob('*.json')):
        spec,m=load(path)
        specs.append(spec)
        if spec.get('state','active') in ('delisted','revoked'):
            continue
        require(len(spec.get('previews',[]))<=6,'Too many previews')
        for key in spec.get('previews',[]):
            require(len(key)==64 and all(c in '0123456789abcdef' for c in key),'Bad preview hash')
            if not (out/key).exists():
                src,tag=spec['source'],spec['entry']['tag']
                data=get(f'https://github.com/{src}/releases/download/{tag}/{key}',512*1024)
                require(digest(data)==key,'Preview changed')
                (out/key).write_bytes(data)
    records=json.loads(history.read_bytes()) if history.exists() else {}
    collect(specs,records,today)
    root=build(specs,out,records,today)
    history.write_text(json.dumps(records,sort_keys=True),encoding='utf8')
    return root


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--approve')
    args=parser.parse_args()
    out=Path('state/public')
    out.mkdir(parents=True,exist_ok=True)
    today=dt.datetime.now(dt.timezone.utc)
    now=int(today.timestamp())
    renew = os.getenv("RENEW_STABLE") == "true"
    channel='stable' if args.approve or renew else 'testing'
    if renew:
        key=Ed25519PublicKey.from_public_bytes(bytes.fromhex(os.environ['STABLE_PUBLIC']))
        root=refresh_stable(out,key,now,json.loads(Path('state/stats.json').read_bytes()))
    elif args.approve:
        key=Ed25519PublicKey.from_public_bytes(bytes.fromhex(os.environ['TESTING_PUBLIC']))
        root=promote(out,key,args.approve,now)
    else:
        root=prepare(Path('entries'),out,Path('state/stats.json'),today.date())
    key=Ed25519PrivateKey.from_private_bytes(bytes.fromhex(os.environ['SIGNING_SEED']))
    sign(root,out,key,channel,now,now)
    expected=Ed25519PublicKey.from_public_bytes(bytes.fromhex(os.environ[channel.upper()+'_PUBLIC']))
    packet=json.loads((out/f'{channel}.json').read_bytes())
    expected.verify(bytes.fromhex(packet['signature']),packet['payload'].encode())
    prune(out)
    print(channel,digest((out/f'{channel}.json').read_bytes()))
