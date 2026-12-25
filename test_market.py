import datetime as dt
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from review import check
from publish import prepare, prune
from unittest.mock import patch

from market import build, refresh_stable, digest, encode, promote, sign, Ed25519PrivateKey
from stats import collect
from ranking import metrics, rank

TODAY=dt.date(2026,12,26)


def spec(i):
    repo='author/repo'
    text=encode(dict(apiVersion=3,id=f'org.demo.p{i}',version='1.0.0',
                     author='Demo',name={'en':'Plugin '+str(i)},description={'en':'Play media'},
                     repository=dict(owner='author',name='repo',manifest=f'p{i}.opplugin.json'),
                     runtime='wasm')).decode()
    entry=dict(tag='v1.0.0',manifest=text,digest='sha256:'+digest(text.encode()),
               module=dict(name=f'p{i}.wasm',size=10,digest='sha256:'+'1'*64))
    return dict(source=repo,entry=entry,license='MIT',listed='2026-12-01',commit='a'*40)


class Market(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out=Path(tmp.name)

    def test_pages_and_tampering(self):
        rows=[spec(i) for i in range(99)]
        rows[0]['state']='revoked'
        rows[1]['state']='delisted'
        root=build(rows,self.out,{},TODAY)
        self.assertEqual(root['revoked'],['org.demo.p0'])
        self.assertEqual(len(root['pages']),2)
        key=Ed25519PrivateKey.generate()
        sign(root,self.out,key,'testing',1,100)
        sha=digest((self.out/'testing.json').read_bytes())
        check=lambda:promote(self.out,key.public_key(),sha,110)
        self.assertEqual(check()['pages'],root['pages'])
        with self.assertRaises(ValueError): promote(self.out,key.public_key(),'a'*64,110)
        with self.assertRaises(ValueError): promote(self.out,key.public_key(),sha,100+15*86400)
        page=self.out/root['pages'][0]['rows']
        page.write_bytes(b'[]')
        with self.assertRaises(ValueError): check()

    def test_daily_delta_and_rotation(self):
        rows=[spec(1),spec(2)]
        records={}
        def feed(day,count,asset=1):
            collect(rows,records,TODAY-dt.timedelta(days=day),lambda *_:[
                dict(name='p1.wasm',id=asset,download_count=count),
                dict(name='p2.wasm',id=2,download_count=4)])
        feed(2,100)
        feed(1,105)
        feed(1,105)
        feed(0,1000,3)
        self.assertEqual(metrics(records,TODAY)['org.demo.p1'][0],5)
        items=[dict(id='org.demo.p'+str(i),source='org/demo',kind='plugin',listed='2026-01-01') for i in range(12)]
        self.assertEqual(rank(items,records,TODAY)[0]['id'],'org.demo.p1')
        self.assertEqual(rank(items,{},TODAY),rank(items[::-1],{},TODAY))
        self.assertNotEqual(rank(items,{},TODAY),rank(items,{},TODAY-dt.timedelta(days=1)))

    def test_invalid(self):
        a=spec(1)
        for bad in [[a,a],[dict(a,source='repo/other')],[dict(a,listed='2027-01-01')],
                    [dict(a,commit='main')],[dict(a,kind='icons')],[dict(a,previews=['../file'])]]:
            with self.assertRaises(ValueError):build(bad,self.out,{},TODAY)

    def test_review_and_publish(self):
        folder=self.out/'entries'
        folder.mkdir()
        entry=folder/'org.demo.p2.json'
        old=self.out/'before.json'
        entry.write_bytes(encode(spec(2)))
        check(entry,old,self.out,False)
        with self.assertRaises(ValueError):
            check(entry,entry,self.out,False)
        with patch('publish.collect') as collect:
            root=prepare(folder,self.out/'site',self.out/'stats.json',TODAY)
            collect.assert_called_once()
        sign(root,self.out/'site',Ed25519PrivateKey.generate(),'testing',7,100)
        orphan=self.out/'site'/('b'*64)
        orphan.write_bytes(b'orphan')
        prune(self.out/'site')
        self.assertFalse(orphan.exists())

    def test_downloaded_assets(self):
        row = spec(3)
        raw = b'plugin data'
        mod = row['entry']['module']
        mod.update(size=len(raw), digest='sha256:'+digest(raw))
        entry = self.out/'org.demo.p3.json'
        entry.write_bytes(encode(row))
        manifest = row['entry']['manifest'].encode()
        tag = row['entry']['tag']
        def get(url, limit):
            if '/commits/' in url:
                return encode(dict(sha=row['commit']))
            if '/tags/' in url:
                return encode(dict(tag_name=tag, prerelease=False, draft=False, published_at=row['listed']))
            if url.endswith('.opplugin.json'):
                return manifest
            return raw
        with patch('review.get', side_effect=get):
            check(entry,self.out/'missing',self.out,True)
            self.assertEqual((self.out/mod['name']).read_bytes(),raw)
            raw = b'wrong bytes'
            with self.assertRaisesRegex(ValueError,'Release mismatch'):
                check(entry,self.out/'missing',self.out,True)

    def test_stable_renewal(self):
        key=Ed25519PrivateKey.generate()
        rows=[spec(i) for i in range(100)]
        rows[0]['state']='revoked'
        root=build(rows,self.out,{},TODAY)
        now=int(dt.datetime.combine(TODAY,dt.time(),tzinfo=dt.timezone.utc).timestamp())
        sign(root,self.out,key,'stable',now,now)
        sign(build([spec(600)],self.out,{},TODAY),self.out,key,'testing',now,now)
        fresh=refresh_stable(self.out,key.public_key(),now+86400,{})
        def listing(tree):
            return {row['id']:(row['detail'],labels)
                    for page in tree['pages']
                    for row,labels in zip(json.loads((self.out/page['rows']).read_bytes()),
                                         json.loads((self.out/page['locales']['en']).read_bytes()),strict=True)}
        self.assertEqual(listing(root),listing(fresh))
        self.assertEqual(fresh['revoked'],root['revoked'])
        with self.assertRaises(ValueError):
            refresh_stable(self.out,key.public_key(),now+15*86400,{})

    def test_large(self):
        result=build((spec(i) for i in range(10000)),self.out,{},TODAY)
        self.assertEqual(len(result['pages']),105)
        self.assertEqual(len(json.loads((self.out/result['pages'][-1]['rows']).read_bytes())),16)
