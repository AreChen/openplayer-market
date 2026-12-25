"""Prepare a review diff from the official catalog-v5.json and previews.json release assets."""
import argparse
import datetime as dt
import json
from pathlib import Path
from market import validate, require, OFFICIAL


def sync(catalog, images, directory, today):
    require(catalog['source']==OFFICIAL and catalog['schema']==5,'Wrong upstream')
    directory.mkdir(parents=True,exist_ok=True)
    for entry in catalog['entries']:
        m=validate(entry,OFFICIAL)
        pid=m['id']
        dest=directory/(pid+'.json')
        old=json.loads(dest.read_bytes()) if dest.exists() else {}
        require(old.get('source',OFFICIAL)==OFFICIAL,'Publisher conflict')
        if old.get('entry')==entry:
            continue
        require(pid in images and images[pid], 'Missing preview for '+pid)
        kind='plugin'
        if m.get('runtime')=='theme':
            kind='icons' if pid.endswith(('.rounded','.outline')) else 'complete'
        doc=dict(source=OFFICIAL,entry=entry,kind=kind,listed=old.get('listed',today),
                 license=old.get('license','MIT'),previews=images[pid],state=old.get('state','active'))
        dest.write_text(json.dumps(doc,sort_keys=True,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('catalog',type=Path)
    p.add_argument('previews',type=Path)
    p.add_argument('--out',type=Path,default=Path('entries'))
    args=p.parse_args()
    sync(json.loads(args.catalog.read_bytes()),json.loads(args.previews.read_bytes()),args.out,
         dt.datetime.now(dt.timezone.utc).date().isoformat())
