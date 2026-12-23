"""Synthetic differential and end-to-end tests. No remote requests."""
import json
import threading
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from itertools import combinations,product
from random import Random
import core314 as c
import price314 as p
import report314 as rep
import window314 as ui
from test314 import BIDS,sample


class PricingTests(unittest.TestCase):
    def test_price_monotone_and_exact_tick(self):
        r=sample()
        rows=[c.offer(*v) for v in r['offers']]
        for v in ('W','BUFF','C5','UU','X'):
            result=p.best_price(rows,BIDS,'F',.477,v)
            self.assertTrue(result['complete'])
            self.assertGreater(result['price'],0)
            step=1/result['scale']
            nine=result['plan']['items'][:-1]
            for change in (0,1):
                item=c.offer('F',.477,v,round(result['price']+change*step,4))
                self.assertEqual(c.assess(nine+(item,),BIDS)['pass_model'],not change)

    def test_restrictions(self):
        rows=[c.offer(*v) for v in sample()['offers']]
        self.assertEqual(p.best_price(rows,dict(BIDS,M0=[1]),'M',.26,'W')['status'],'missing')
        self.assertEqual(p.best_price(rows,BIDS,'M',.26,'W',no_f=True)['status'],'none')
        self.assertEqual(p.best_price(rows,BIDS,'M',.26,'W',extra=500)['status'],'none')
        self.assertEqual(p.best_price(rows,BIDS,'M',.26,'W',budget=0)['status'],'unknown')
        self.assertEqual(p.best_price(rows,BIDS,'M',.26,'W',max_patterns=0)['status'],'unknown')

    def test_reject_peak_and_minimum_cash(self):
        rows=[c.offer(*v) for v in sample()['offers']]
        for y in ([999999]*3,[12000]*3):
            self.assertEqual(p.best_price(rows,dict(BIDS,F0=y),'M',.26,'W')['status'],'none')

    def test_requires_nine_other_assets(self):
        r=sample()
        rows=[c.offer(*v) for v in r['offers'][:9]]
        self.assertGreater(p.best_price(rows,BIDS,'M',.26,'W')['price'],0)
        rows.append(c.offer('M',.197,'BUFF',1))
        val=p.best_price(rows,BIDS,'M',.1970000001,'UU')
        self.assertEqual(val['status'],'none')

    def test_small_domain_brute_force(self):
        rng=Random(941)
        for trial in range(9):
            rows=[]
            for j,s in enumerate('FFFFMMMMZZ'):
                w=.451+.004*j if s=='F' else .199+.002*j
                rows.append(c.offer(s,w,'W',rng.uniform(1,6)))
                if j in (0,4,6):
                    rows.append(c.offer(s,w,'UU',rng.uniform(8,45),6.6))
            b={k:sorted((rng.randrange(29000,79000) for _ in range(3)),reverse=True) for k in BIDS}
            fee=rng.random()
            venue=['W','BUFF','UU'][trial%3]
            pin='A' if trial%2 else 'M'
            result=p.best_price(rows,b,pin,.212,venue,6.6,fee)
            self.assertTrue(result['complete'])
            scale=result['scale']
            peak=0
            # No branch pruning, no price upper bound. Evaluate each basket at the
            # reported next tick and require a valid 10-item witness at the last tick.
            ticks=round((result['price'] or 0)*scale)
            for pack in combinations(c.pool(rows).values(),9):
                for selected in product(*(d.values() for d in pack)):
                    for tick in [ticks,max(ticks+1,scale//100)]:
                        if tick<scale//100:continue
                        a=c.offer(pin,.212,venue,tick/scale,6.6)
                        if c.assess(selected+(a,),b,fee)['pass_model']:peak=max(peak,tick)
            self.assertEqual(ticks,peak)

    def test_conservative_when_too_clean(self):
        rows=[c.offer('M',.151+i*.001,'W',3) for i in range(5)]
        rows += [c.offer('H',.071+i*.001,'W',3) for i in range(4)]
        self.assertEqual(p.best_price(rows,BIDS,'M',.17,'W')['status'],'unknown')

    def test_decimals_inputs(self):
        self.assertEqual(p.parse(' z，0.23，uu '),('Z',.23,'UU'))
        for bad in ('S,1,W','F,nan,W','P,.16,X','A,.28,<bad>','O,.18,UU','M,0.15','H,0.25,W'):
            with self.assertRaises(ValueError):p.parse(bad)

    def test_offline_recompute_not_counted(self):
        with tempfile.TemporaryDirectory() as d,patch('collector.request_once') as net:
            folder=Path(d)
            raw=rep.review(sample(),c.FX,0)
            stats=rep.stats([raw])
            raw['reverse_price']=[{'fake':True}]
            src=folder/'src.json'
            src.write_text(json.dumps(dict(format=rep.VERSION,rounds=[raw])))
            ui.run(8,'','',{},c.FX,0,threading.Event(),lambda *x:None,src=src,
                   folder=folder,query='M,0.22,UU')
            net.assert_not_called()
            f=next(folder.glob('replay314*.json'))
            obj=json.loads(f.read_text(encoding='utf8'))
            self.assertEqual(stats,obj['summary'])
            self.assertEqual(len(obj['rounds'][0]['reverse_price']),3)
            self.assertIn('反算第十件',f.with_suffix('.html').read_text(encoding='utf8'))


if __name__=='__main__':unittest.main()
