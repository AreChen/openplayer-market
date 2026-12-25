"""Public GitHub release counters. Run once a day on reviewed descriptors only."""
import argparse
import datetime as dt
import json
import os
from collections import defaultdict
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import URLError
from ranking import observe, signals
from market import validate, require


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def fetch(repo, tag):
    headers={'User-Agent':'OpenPlayer-market'}
    if token:=os.environ.get('GH_TOKEN'):
        headers['Authorization']='Bearer '+token
    request=Request(f'https://api.github.com/repos/{repo}/releases/tags/{tag}',headers=headers)
    with build_opener(NoRedirect).open(request,timeout=20) as response:
        obj=json.loads(response.read(8<<20))
    require(obj['tag_name']==tag and not obj['prerelease'] and not obj['draft'],'Not a public release')
    return obj['assets']


def collect(specs,records,today,request=fetch):
    groups=defaultdict(dict)
    for spec in specs:
        entry,src=spec['entry'],spec['source']
        m=validate(entry,src)
        if spec.get('state','active')!='active':
            continue
        names=groups[(src,entry['tag'])]
        for name in signals(entry):
            require(name not in names or names[name]==m['id'],'Ambiguous release asset')
            names[name]=m['id']
    for (repo,tag),names in groups.items():
        try:
            assets=request(repo,tag)
        except (URLError,TimeoutError,ValueError):
            print('No new observations for',repo,tag)
            continue
        observe(records,names,repo,assets,today)
    cutoff=str(today-dt.timedelta(days=30))
    for rec in records.values():
        samples=rec['samples']
        baseline=max((day for day in samples if day<=cutoff),default=None)
        rec['samples']={k:v for k,v in samples.items() if k>cutoff or k==baseline}
    return records


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('directory',type=Path)
    p.add_argument('state',type=Path)
    args=p.parse_args()
    records=json.loads(args.state.read_bytes()) if args.state.exists() else {}
    specs=[json.loads(path.read_bytes()) for path in sorted(args.directory.glob('*.json'))]
    collect(specs,records,dt.datetime.now(dt.timezone.utc).date())
    args.state.write_text(json.dumps(records,sort_keys=True),encoding='utf8')
