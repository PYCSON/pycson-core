import unittest,tempfile,json
from pathlib import Path
from dataclasses import replace
from itertools import combinations
from unittest.mock import patch
import test39,test38,window310
from refill310 import *

class Offline310(unittest.TestCase):
    def sample(self):
        return test39.T39().sample('MixST')
    def test_older(self):
        with patch.object(collector,'request_once',side_effect=AssertionError('HTTP')):
            for mode in ('Cla_Normal','AltCla'):
                data=test38.Test38().snap(mode)
                z=study(data)
                self.assertIn('只有一轮',local_page(z))
    def test_output(self):
        with tempfile.TemporaryDirectory()as tmp:
            d=self.sample();folder=Path(tmp);source=folder/'sample.json'
            source.write_text(json.dumps(d),encoding='utf8')
            with patch.object(collector,'request_once',side_effect=AssertionError('HTTP')):
                out=window310.calculate(source,folder/'Reports')
                html=out.read_text('utf8')
                self.assertIn('反算一至四件',html)
                self.assertNotIn('LOCAL-FAKE',html)
                self.assertEqual(json.loads(source.read_text()),d)
                with self.assertRaises(ValueError):window310.calculate(out,folder)
    def test_reuse(self):
        for minutes in (20,31):
            d=self.sample();d['samples'].append(test39.T39().later(d['samples'][0],minutes))
            h=study(d);self.assertEqual(h[-1]['used'],10 if minutes==20 else 0)
            self.assertEqual(h[-1]['ok'],minutes==20)
            self.assertIn('补料',local_page(h))
    def test_depth(self):
        for below in [True,False]:
            d=self.sample()
            for b in d['samples'][0]['books'].values():
                if below:b['unknown_quotes'][2]['price']=100
                else:b['unknown_quotes']=b['unknown_quotes'][:2]
            r=study(d)[0]
            self.assertFalse(r['nom'])
            self.assertIsNone(r['p']['fullcap'])
    def test_capacity(self):
        d=self.sample();v=study(d)[0];a=v['live'];ten=list(a)
        second=['A'+i for i in ten]
        for i,j in zip(ten,second):a[j]=replace(a[i],asset=j,listing=j)
        q=Quotes(v['s']['books'],1,False)
        for cap,length in [(2,3),(1,3),(1,2)]:
            for n,rows in q.items():
                rows[1]['remaining']=cap
                if length==2:del rows[2:]
            p=price39(a,ten,q);r=price39(a,second,q)
            with self.assertRaises(ValueError):collide310(a,q,p,p)
            z=collide310(a,q,p,r)
            self.assertGreater(z['same'],0)
            self.assertEqual(z['shared']>0,cap==1)
            self.assertEqual(z['ev']is None,length==2)
            if cap==1 and length==3:self.assertGreater(z['loss'],0)
    def test_limits(self):
        z=study(self.sample())[0]
        self.assertEqual(len(z['limits']),4)
        for r in z['limits']:
            self.assertLessEqual(r['cap3'],r['cap'])
            p=z['p'];a=round(p['ask']*1000)-r['spend']+r['cap']
            self.assertGreaterEqual(val(p['gross'],a/1000,200),1-1e-9)
            self.assertLess(val(p['gross'],(a+1)/1000,200),1)
    def test_refill_oracle(self):
        d=self.sample();z=study(d)[0];a=z['live'];q=Quotes(z['s']['books'],1,False)
        ten=list(a);new=[]
        for j,i in enumerate(ten[::3]):
            k='B'+i;new.append(k)
            a[k]=replace(a[i],asset=k,listing=k,price=a[i].price-10*j)
        slots,n=refill(a,ten,set(new),q)
        self.assertEqual(n,4)
        for k in range(1,5):
            best=max(p['extra']for x in combinations(ten,10-k)for y in combinations(new,k)if(p:=price39(a,x+y,q)))
            self.assertAlmostEqual(best,slots[k]['extra'])
            self.assertEqual(len(set(slots[k]['d'])&set(new)),k)
        self.assertFalse(refill(a,ten,set(ten),q)[0])
    def test_prisma(self):
        d=self.sample();s=d['samples'][0]
        self.assertEqual(len(depth310(s)),2)
        self.assertIn('Prisma 2 的两款',local_page(study(d)))
        rows=s['books'][PFX+CORE310[0][0]]['unknown_quotes']
        for o in rows:o['remaining']=1
        rows[0].update(price=10000,remaining=5)
        rows[1].update(price=10000)
        rows[2].update(price=9500)
        x=depth310(s)[0]
        self.assertEqual(x['drop'],5)
        rows[1]['remaining']=2
        self.assertEqual(depth310(s)[0]['drop'],0)
        rows[1]['filters']={'float_max':.52}
        self.assertIsNone(depth310(s)[0]['drop'])
