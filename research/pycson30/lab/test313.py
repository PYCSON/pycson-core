"""Regression checks on anonymous data, price gates and failed baskets."""
import unittest
from result313 import *
class Lab(unittest.TestCase):
    def test_duplicate_hours_and_cutoff(self):
        start=END-7*DAY
        past=[[start-j*DAY,500]for j in range(8,0,-1)]
        first=[[start,560],[start+1,490],[start+2,100],[start+3600,440],[END,100]]
        h={'a':dict(sales=past+first,asof=END)}
        x=purchase(h,{'a':10},start,'q25')
        self.assertEqual(x['count'],2);self.assertAlmostEqual(x['ask'],.930);self.assertFalse(x['complete'])
        self.assertNotIn('fixed',week(h,{'a':10},[],start,'q25'))
        self.assertIsNone(purchase(h,{'a':10},start-DAY,'median'))
    def test_bounds(self):
        for k,z in get('solve313').items():
            if z['best']:self.assertGreaterEqual(z['upper']+1e-6,z['best']['net'])
            if k[1]=='3':self.assertLess(z['upper'],0)
        for k,z in get('single313').items():self.assertLess(z['ub'],0)
    def test_price(self):
        p=profile('C3None6',get('solve313'));v=mp9(p)
        self.assertLess(v['usdMax'],10.691)
        self.assertGreater(v['usdMax'],10.689)
        self.assertLess(v['sumWearMax'],.560)
        self.assertGreater(v['sumWearMax'],.559)
        self.assertLess(p['profits'][2],0);self.assertGreater(p['profits'][1],0)
        self.assertGreater(charge({'M':95,'W':3,'new':2}),charge({'M':95,'W':5}))
    def test_days(self):
        weeks=get('week313')
        for k in ('C3None6','D3None6','D3None6z'):
            q=[x['q25']for x in weeks[k]['weeks']]
            self.assertEqual(len(q),8)
            self.assertFalse(any(x.get('capped',0)>0 for x in q))
            for a in q:
                self.assertEqual(a['complete'],'fixed'in a)
                self.assertEqual(a['complete'],a['count']==10)
                if 'capped'in a:self.assertLessEqual(a['capped'],a['fixed']+.000001)
    def test_physical(self):
        for key in ('C3None6','D3None6','D3None6z'):
            data={(n,w): (p,q,r)for i,n,w,p,q,r in src312(key[0],G)}
            z=get('solve313')[key]['best']
            self.assertEqual(len({(n,w)for n,w,p,m in z['inputs']}),10)
            for n,w,p,m in z['inputs']:
                a,b,r=data[n,w];self.assertEqual(p,a if m=='W' else b)
                self.assertTrue(m=='W'or r>=90)
                if key.endswith('z'):self.assertFalse(n.startswith(FAL))
if __name__=='__main__':unittest.main()
