import tempfile, unittest
from unittest.mock import patch
import test38, watch39,window39
from window39 import *

class T39(unittest.TestCase):
    fake=test38.Test38.fake
    later=test38.Test38.later
    def sample(self,m='MixST',meth=None):
        self.cfg=KITS[m];self.clk=clk=test38.Clock()
        with patch.object(watch39,'LIVE',True),patch.object(collector,'request_once',meth or self.fake),patch.object(time,'monotonic',lambda:clk.t):
            s=collect39('LOCAL-FAKE-STRING',m,{},{},{},lambda _:None,clk)
        self.assertNotIn('LOCAL-FAKE-STRING',json.dumps(s))
        return dict(format=FORM[m]+'_WATCH',mode=m,samples=[s])
    def test_modes(self):
        for m,c in KITS.items():
            self.assertEqual(set(c['search']),{n for j in range(74)for n in wheel(c,j,4)})
            self.assertTrue(all(len(wheel(c,j,1))==1 for j in range(7)))
            d=self.sample(m);h=review39(d)
            self.assertTrue(h[0]['pick'],m)
            self.assertTrue(h[0]['nom'],m)
            d['samples'].append(self.later(d['samples'][0]))
            b=review39(d,hist=h)
            self.assertEqual(len(b[-1]['filled']),10)
            self.assertFalse(b[-1]['nom'])
            self.assertEqual(page39(b),page39(review39(d)))
    def test_missing_depth(self):
        d=self.sample()
        for row in d['samples'][0]['books'].values():row['unknown_quotes']=row['unknown_quotes'][:2]
        h=review39(d);self.assertTrue(h[0]['pick']);self.assertFalse(h[0]['nom'])
        d=self.sample();d['samples'].append(self.later(d['samples'][0],31))
        self.assertFalse(review39(d)[1]['filled'])
    def test_retry(self):
        hits=0
        def fail(*args):
            nonlocal hits
            if args[1]and not hits:
                hits+=1;raise collector.Limited(435)
            return self.fake(*args)
        d=self.sample(meth=fail)
        s=d['samples'][0]
        self.assertEqual(s['discovery']['waited'],437)
        self.assertEqual(s['discovery']['names'],2)
        self.assertTrue(review39(d)[0]['pick'])
    def test_stop_and_limit(self):
        for final in (False,True):
            calls=0
            class Stop(test38.Clock):
                def wait(self,x):return not final
            def limited(*args):
                nonlocal calls
                calls+=1;raise collector.Limited()
            maps=[{}for _ in range(3)]
            with patch.object(watch39,'LIVE',True),patch.object(collector,'request_once',limited):
                with self.assertRaisesRegex(collector.Problem,'HTTP_429' if final else 'STOPPED'):
                    collect39('LOCAL-FAKE-STRING','MixST',*maps,lambda _:None,Stop())
            self.assertEqual(calls,6 if final else 1);self.assertFalse(any(maps))
    def test_legacy_and_offline(self):
        d=test38.Test38().snap('Cla_Normal')
        with patch.object(collector,'request_once',side_effect=AssertionError('HTTP')):
            self.assertIn('独立路线',page39(review39(d)))
            with patch.object(watch39,'LIVE',False),self.assertRaises(collector.Problem):
                collect39('','MixST',{},{},{},print,test38.Clock())
    def test_gui_worker(self):
        self.cfg=KITS['MixST'];clk=test38.Clock();msgs=[]
        with tempfile.TemporaryDirectory()as t,patch.object(watch39,'LIVE',True),patch.object(window39,'LIVE',True),patch.object(collector,'request_once',self.fake),patch.object(time,'monotonic',lambda:clk.t):
            root=Path(t)
            worker('LOCAL-FAKE-STRING',2,root,clk,lambda x,y:msgs.append((x,y)))
            self.assertIn('open',[k for k,v in msgs],msgs)
            src=next(root.glob('check39*.json'))
            user=read(src)
            self.assertEqual(user['mode'],'MixST')
            msgs.clear()
            with patch.object(collector,'request_once',side_effect=AssertionError('HTTP')):
                worker('',0,root,clk,lambda x,y:msgs.append((x,y)),src)
            self.assertIn('open',[k for k,v in msgs],msgs)
            for f in root.iterdir():self.assertNotIn('LOCAL-FAKE-STRING',f.read_text(encoding='utf8'))
    def test_all_rows(self):
        for m,c in KITS.items():
            d=self.sample(m);s=d['samples'][0]
            for i,v in c['d'].items():
                if i not in c['ref']['cash']:
                    s['frame']['d'][str(len(s['frame']['d'])+1)]=v[:3]
            h=review39(d)
            self.assertEqual(h[0]['kept'],len(c['d']))
            self.assertTrue(h[0]['pick'])
    def test_day_simulated(self):
        self.cfg=KITS['MixST'];clk=test38.Clock();msgs=[]
        t0=collector.now()
        with tempfile.TemporaryDirectory()as t,patch.object(watch39,'LIVE',True),patch.object(window39,'LIVE',True),patch.object(collector,'request_once',self.fake),patch.object(time,'monotonic',lambda:clk.t),patch.object(collector,'now',lambda:t0+timedelta(seconds=clk.t)):
            folder=Path(t)
            worker('LOCAL-FAKE-STRING',4,folder,clk,lambda x,y:msgs.append(y)if x in ('saved','open')else None)
            self.assertEqual(len(msgs),75)
            d=read(next(folder.glob('check39*.json')))
            self.assertEqual(len(d['samples']),74)
            self.assertEqual(sum(len(r['filled']) for r in review39(d)),10)
            self.assertNotIn('LOCAL-FAKE-STRING',json.dumps(d))
if __name__=='__main__':unittest.main()
