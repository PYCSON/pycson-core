"""Offline tests, including small-domain enumerations independent of the bound."""
import json
import unittest
from itertools import combinations,product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from random import Random
import threading

import core314 as c
import depthcheck314 as dc
import ceiling314 as ce
import window314 as ui
import prepare314 as init
import report314 as rep
from test314 import sample,BIDS
from test_speed314 import Tape


class TestDepth(unittest.TestCase):
    def test_component_cap(self):
        self.assertAlmostEqual(ce.capped([90,5,5]),10/.55)
        self.assertAlmostEqual(ce.capped([45,45,2]),20)
        self.assertAlmostEqual(ce.capped([30,40,30]),100)
        self.assertEqual(ce.capped([10,8]),0)

    def test_full_domain(self):
        self.assertEqual(len(list(ce.patterns('FMZAKH'))),2667)
        self.assertEqual(len(list(ce.patterns('FMZA'))),206)

    def test_single_source_and_multivenue_upper(self):
        rng=Random(3142)
        for case in range(15):
            rows=[]
            for s in 'FFFFMMMMZZAA':
                w=rng.uniform(.45,.51) if s=='F' else rng.uniform(.236,.296)
                rows.append(c.offer(s,w,'W',rng.uniform(.1,19)))
                if rng.random()<.27:
                    rows.append(c.offer(s,w,'UU',rng.uniform(1,85)))
            b={x:sorted((rng.randint(34000,135000) for _ in range(3)),reverse=True) for x in BIDS}
            fee=rng.random()
            report=dc.calculate(rows,b,fee)
            bounds={o['mix']:o for o in report['records']}
            count=0
            for group in combinations(c.pool(rows).values(),10):
                for picks in product(*(d.values() for d in group)):
                    if sum(v[3] for v in picks)>=c.MAX_SUM:continue
                    r=c.assess(picks,b,fee)
                    u=bounds[r['mix']]
                    self.assertLessEqual(r['net'][2],u['third_max'])
                    self.assertLessEqual(u['cost_floor'],r['cost'])
                    if r['peak']<=.45:
                        self.assertLessEqual(min(r['net'][2],r['net'][1]-1),u['margin'])
                    count+=1
            self.assertGreater(count,0)

    def test_no_third_means_no_value(self):
        r=sample()
        r['bids']=dict(BIDS,F0=[10000])
        v=dc.inspect(r,c.FX,0)
        self.assertEqual(v['missing'],['F'])
        self.assertIsNone(v['third_best'])
        self.assertEqual(v['patterns'],0)

    def test_no_reuse_on_two_sites(self):
        rows=[c.offer(*v) for v in sample()['offers'][:-1]]
        rows.extend(c.offer(s,w,'UU',30) for s,w,_,_ in sample()['offers'][:-1])
        self.assertFalse(dc.calculate(rows,BIDS,0)['records'])

    def test_frozen_complete_or_replacements(self):
        r=rep.review(sample(),c.FX,0)
        v=dc.inspect(r,c.FX,0)
        self.assertEqual(v['trial']['positive'],1)
        self.assertTrue(v['trial']['passing'])
        self.assertEqual([p['result'] for p in v['removals']],['blocked']*10)
        r=rep.review(sample(6),c.FX,0)
        self.assertEqual([p['result'] for p in dc.inspect(r,c.FX,0)['removals']],['alternative']*10)

    def test_named_only_stress_and_price_floor(self):
        r=rep.review(sample(),c.FX,0)
        r['distinct']={}
        dc.attach(r,c.FX,0)
        self.assertIn('不足三笔',dc.card(r))
        r=rep.review(sample(),c.FX,500)
        dc.attach(r,c.FX,500)
        self.assertIn('十件标价合计至少',dc.card(r))

    def test_malformed_keys_and_ladders(self):
        with self.assertRaises(ValueError):
            ce.bounds([('F','x','W',1,.3),('F','x','X',2,.4)],{})
        with self.assertRaises(ValueError):
            ce.bounds([('F','x','W',1,.3)],{'F0':[5,8,7]})
        with self.assertRaises(ValueError):
            init.decode([['bad','Z',.25]])

    def test_offline_replay_ignores_injected_plan(self):
        with TemporaryDirectory() as f,patch('collector.request_once') as net:
            folder=Path(f)
            v=rep.review(sample(),c.FX,0)
            v['depthcheck']={'trial':{'positive':9000}}
            src=folder/'test.json'
            src.write_text(json.dumps(dict(format=rep.VERSION,rounds=[v])))
            ui.run(8,'','',{},c.FX,0,threading.Event(),lambda *a:None,src=src,folder=folder)
            net.assert_not_called()
            out=next(folder.glob('replay314_*.json'))
            self.assertEqual(json.loads(out.read_text())['rounds'][0]['depthcheck']['trial']['positive'],1)
            self.assertIn('配比扩展检查',out.with_suffix('.html').read_text(encoding='utf8'))

    def test_warm_start_no_price_persistence(self):
        with TemporaryDirectory() as f:
            folder=Path(f)
            tape=Tape(per=2)
            row=tape.first[0]
            tape.groups[row['name']]['listings'].pop(0)
            (folder/'warm314.json').write_text(json.dumps([[row['item_id'],'F',row['float']]]))
            tape.second[0]['price']=99999
            with patch.object(ui,'ROOT',folder),tape.offline():
                ui.run(7,'local-test','',{},c.FX,0,tape.clock,lambda *a:None,folder=folder)
            txt=next(folder.glob('check314_*.json')).read_text()
            self.assertNotIn(row['item_id'],txt)
            self.assertNotIn('local-test',txt)
            panel=json.loads(txt)['rounds'][0]
            self.assertEqual(panel['timing']['rechecked_extra'],1)
            self.assertEqual(sum(panel['timing']['requests'].values()),6)
            self.assertEqual(max(v[3] for v in panel['offers']),99.999)
            (folder/'OFFLINE_ONLY').touch()
            self.assertFalse(init.load(folder))


if __name__=='__main__':
    unittest.main()
