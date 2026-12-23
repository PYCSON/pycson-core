"""In-memory fixtures only. HTTP is forbidden during offline analysis."""
import unittest,tempfile,json
from pathlib import Path
from dataclasses import replace
from itertools import combinations
from unittest.mock import patch
import test39,test38,window311
from independent311 import *

class Test311(unittest.TestCase):
    def test_older(self):
        for mode in ('Cla_Normal','AltCla'):
            data=test38.Test38().snap(mode)
            with patch.object(collector,'request_once',side_effect=AssertionError('HTTP')):
                h=inspect311(data)
                self.assertIn('只有一轮',local311(h))
                self.assertFalse(h[0]['comparable'])
    def test_simulated(self):
        for mode in KITS:
            for gap in [20,31]:
                t=test39.T39();d=t.sample(mode)
                d['samples'].append(t.later(d['samples'][0],gap))
                with patch.object(collector,'request_once',side_effect=AssertionError('HTTP')):
                    z=inspect311(d)
                    self.assertEqual(z[1]['comparable'],gap==20)
                    self.assertIn('换四件',local311(z))
                    self.assertIsNotNone(z[0]['caps'][6]['best'])
                    if mode=='MixST':
                        self.assertIsNone(z[0]['caps'][0]['best'])
                        self.assertFalse(z[1]['confirmation'])
    def test_cap(self):
        s,a=next(iter(session(test39.T39().sample())))
        q=Quotes(s['books'],1,False)
        for j,x in enumerate([x for x in a.values() if x.col!=CORE311]*2):
            k='F'+str(j);a[k]=replace(x,asset=k,listing=k,price=x.price+j)
        # Twelve materials including at most two Prisma 2, repeated in
        # opposite order. Check every feasible basket against the upper.
        for i,x in list(a.items()):
            if x.col==CORE311 and len(a)>12:del a[i]
        for pool in [a,dict(reversed(a.items()))]:
            z=search311(pool,q)
            for cap,r in z.items():
                rows=[p['extra']for take in combinations(pool,10)
                      if sum(pool[i].col==CORE311 for i in take)<=cap and (p:=price39(pool,take,q))]
                self.assertTrue(rows)
                self.assertGreaterEqual(r['ub']+1e-7,max(rows))
                self.assertIsNotNone(r['best'])
                self.assertLessEqual(r['best']['extra'],max(rows)+1e-7)
    def test_pair(self):
        a={str(i+1):item('manual',str(i+1),str(i+1),PAIR[i%2],'0.48'if i%2 else '0.60',4500+i)for i in range(12)}
        q=Quotes({n:dict(orders=[],unknown_quotes=[dict(remaining=1,filters={},price=v)for v in [80000,60000,59000]])for n in EXPECTED},1,False)
        self.assertIsNone(watch_pair(a,q,True)['floor'])
        a['99']=item('manual','99','99',BOOST[-1],'0.48',4600)
        v=watch_pair(a,q,True)
        self.assertAlmostEqual(v['best']['ask'],v['floor'])
        self.assertEqual(v['counts'],[6,6,1])
        self.assertAlmostEqual(v['best']['extra'],v['ub'],6)
        p=watch_pair(a,q)
        self.assertEqual(p['floor'],45.045)
        self.assertAlmostEqual(p['best']['ask'],p['floor'])
        self.assertTrue(strong(p['best']))
        self.assertAlmostEqual(p['best']['extra'],p['ub'],6)
        for orders in q.values():orders.pop()
        self.assertIsNone(watch_pair(a,q)['best']['fullcap'])
        for orders in q.values():orders.pop()
        self.assertIsNone(watch_pair(a,q)['ub'])
    def test_export(self):
        with tempfile.TemporaryDirectory()as tmp:
            d=test39.T39().sample()
            source=Path(tmp)/'input.json';source.write_text(json.dumps(d),encoding='utf8')
            with patch.object(collector,'request_once',side_effect=AssertionError('HTTP')):
                out=window311.calculate(source,Path(tmp)/'Reports')
                html=out.read_text('utf8')
                self.assertIn('固定路线观察',html)
                self.assertNotIn('LOCAL-FAKE',html)
                self.assertEqual(json.loads(source.read_text()),d)
                with self.assertRaises(ValueError):window311.calculate(out,Path(tmp))
