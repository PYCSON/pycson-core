"""Validation by deterministic examples, no HTTP."""
import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
import test39,test38,window312
from inventory312 import *
class Test312(unittest.TestCase):
    def fixture(self,n=3,dt=20):
        t=test39.T39();data=t.sample('MixST')
        for j in range(n-1):data['samples'].append(t.later(data['samples'][-1],dt))
        return data
    def test_three(self):
        d=self.fixture()
        with patch.object(collector,'request_once',side_effect=AssertionError('no IO')):
            h,w=inspect312(d)
            self.assertTrue(w);self.assertIn('当前为 StatTrak',local312((h,w)))
            for t in w:
                z=t['prices'];p=z['早购'];q=z['分三批'];r=z['晚购']
                self.assertEqual(p['held'],r['held']);self.assertEqual(q['count'],10)
                self.assertLess(p['net'],q['net']);self.assertLess(q['net'],r['net'])
                self.assertAlmostEqual(p['net']+p['interest'],r['net'])
    def test_gap(self):
        self.assertFalse(inspect312(self.fixture(dt=31))[1])
    def test_exposure(self):
        d=self.fixture();h,_=inspect312(d);tape=session(d)
        p=h[0]['caps'][6]['best'];s,a=tape[-1]
        j=min(p['d'],key=lambda i:a[i].price);del a[j]
        r=freeze(p,tape,[0]*6+[2]*4)
        self.assertIsNone(r['net']);self.assertEqual(r['count'],9);self.assertGreater(r['held'],0)
        self.assertEqual(freeze(p,tape,[0]*10)['count'],10)
    def test_older(self):
        for m in ('Cla_Normal','AltCla'):
            d=test38.Test38().snap(m)
            with tempfile.TemporaryDirectory()as k:
                file=Path(k)/'sample.json';file.write_text(json.dumps(d))
                out=window312.calculate(file,Path(k))
                self.assertIn('普通保密跨平台案例',out.read_text(encoding='utf8'))
    def test_miss(self):
        for p in read(ROOT/'profiles312.json').values():
            self.assertAlmostEqual(sum(row[1]for row in p['outcomes']),1)
            self.assertEqual(crossbook({'books':{}},p)[1],[None,None])
            z={n:dict(unknown_quotes=[],orders=[dict(remaining=1,filters=None,price=999999)]*2)for n,*_ in p['outcomes']}
            v=crossbook({'books':z},p)[1]
            self.assertAlmostEqual(v[0],sum(a*b/1000 for n,a,b,w in p['outcomes'])*float(R)*.98-p['allin'])
            self.assertIsNone(v[1])
    def test_seven(self):
        h,w=inspect312(self.fixture(7))
        self.assertEqual(len(h),7);self.assertTrue(w)
        self.assertIn('跨轮库存模拟',local312((h,w)))
if __name__=='__main__':unittest.main()
