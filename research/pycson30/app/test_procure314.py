"""New rotation, cost breakdown, domestic + USD CSV and run diagnostics. Offline."""
import json
import ssl
import socket
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from itertools import combinations,product

from test314 import BIDS,T,sample
from test_speed314 import Tape
import core314 as c
import observe314 as o
import speed314 as speed
import profit314 as profit
import report314 as rr
import depthcheck314 as dc
import window314 as window
import health314


class RotationTape(Tape):
    def __init__(self):
        super().__init__(per=2)
        self.catalogs=[]
        for code,w in [('D',.32),('E',.419),('B',.311),('L',.395),('G',.402),('T',.272),('R',.22)]:
            name=c.CATALOG[code]
            i=str(10**17+len(self.first))
            row=dict(name=name,item_id=i,paint_index=o.PAINT[code],float=w,
                     price=1567,delivery='instant')
            self.groups[name]=dict(listings=[dict(name=name,item_id=i)])
            self.first.append(row)
            self.second.append(dict(row))

    def mass(self,key,catalog=c.LOOKUP):
        self.catalogs.append(catalog)
        self.calls.append('bulk')
        self.clock.wait(self.seconds)
        return {v:self.groups[v] for v in catalog.values()}


class TestSourcing(unittest.TestCase):
    def test_normalization(self):
        for tag,w,cap,group in [('G',.419,1,'M'),('T',.29,.90,'M'),('R',.22,.64,'A')]:
            row=c.offer(o.skin(tag,w),w,'W',1)
            self.assertAlmostEqual(row[3]/1e9,w/cap,places=7)
            self.assertEqual(dc.series(row[0]),group)
        for tag,w in [('G',.379),('G',.45),('T',.38),('R',.381)]:
            with self.assertRaises(ValueError):
                o.skin(tag,w)

    def test_duplicate_across_venues_and_bruteforce(self):
        rows=[]
        for j,tag in enumerate('MMTGGTARSRAZ'):
            raw=.391+j*.001 if tag=='G' else (.177 if tag in 'RA' else .269)+.001*j
            rows.append(c.offer(tag,raw,'W',3+.05*j))
            if j in (1,4,7,8):
                rows.append(c.offer(tag,raw,'Market',3.01-.06*j))
        pool=c.pool(rows)
        expected={}
        for groups in combinations(pool.values(),10):
            for picks in product(*(s.values() for s in groups)):
                v=c.assess(picks,BIDS,.45)
                key=v['mix']
                expected[key]=min(expected.get(key,1e8),v['cost'])
        plans=c.search(rows,BIDS,.45)
        self.assertEqual({p['mix'] for p in plans},set(expected))
        for plan in plans:
            self.assertAlmostEqual(plan['cost'],expected[plan['mix']])
            p=profit.split(plan)
            self.assertAlmostEqual(p['net3'],p['gross']-p['buy_drag']-p['sell_drag'])
        self.assertTrue(profit.pick(plans))

    def test_new_venue_currency_and_clock(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'quotes.csv'
            def parse(venue,unit,last=T+40,header=o.CROSS_COLUMNS):
                path.write_text(header+'\n1,'+venue+','+unit+',G,'+o.label(T)+
                                ',2.34,0.397123456,'+o.label(last)+',2.38,0.397123456\n')
                return o.manual(path,[sample()])[0][0]
            self.assertEqual(parse('Market','USD')[:4],['G',.397123456,'Market',2.38])
            self.assertEqual(parse('BUFF','CNY')[2],'BUFF')
            for v,u,t in [('Market','CNY',40),('UU','USD',40),('Market','USD',20),('W','USD',40)]:
                with self.assertRaises(ValueError):
                    parse(v,u,T+t)

    def test_rotation_and_carry(self):
        t=RotationTape()
        with TemporaryDirectory() as d,t.offline(),patch('prepare314.load',return_value={}):
            folder=Path(d)
            events=[]
            window.run(11,'private-placeholder','',{},c.FX,0,t.clock,lambda *a:events.append(a),
                       folder=folder,tracking=True)
            self.assertEqual(t.catalogs,[c.ROTATE,c.LOOKUP,c.FEVER]*2+[c.ROTATE],events[-2:])
            self.assertEqual(t.calls.count('items'),14)
            self.assertEqual(len(t.calls),42)
            f=next(folder.glob('check314*.json'))
            txt=f.read_text(encoding='utf8')
            self.assertNotIn('private-placeholder',txt)
            self.assertNotIn(t.first[-1]['item_id'],txt)
            frames=json.loads(txt)['rounds']
            self.assertEqual(len(frames),7)
            self.assertEqual(frames[1]['sourcing']['group'],'base')
            self.assertEqual(frames[1]['sourcing']['added'],3)
            self.assertEqual(frames[0]['sourcing']['added'],3)
            self.assertEqual(frames[0]['sourcing']['group'],'supplement')
            self.assertEqual(frames[2]['sourcing']['group'],'fever')
            self.assertEqual(frames[2]['sourcing']['added'],7)
            self.assertEqual(len([r for r in frames[2]['offers'] if r[0] in ('B','D')]),4)
            self.assertEqual(frames[1]['timing']['rechecked_extra'],3)
            replay=rr.replay(f,None,c.FX,0,tracking=True)
            self.assertEqual([x['sourcing'] for x in frames],[x['sourcing'] for x in replay])
            self.assertIn('同一炉从毛利到净额',rr.page(replay,c.FX,0))
            self.assertEqual(len(t.calls),42)

    def test_reject_wrong_paint_or_missing_second(self):
        t=RotationTape()
        t.second[-1]['paint_index']=0
        t.second.pop(-2)
        with t.offline():
            frame=speed.run_one('private',lambda _:None,t.clock,{},'',{},c.FX,0,None,
                                tracking=True,rotate=True)
        self.assertEqual([x[0] for x in frame['offers'] if x[0] in c.EXPANSION],['G'])

    def test_imported_untrusted_timing(self):
        p=rr.review(sample(),c.FX,0)
        profit.compare(p,[c.offer(*x) for x in p['offers']],0,{'discovery_group':'<script>'})
        self.assertEqual(p['sourcing']['group'],'unknown')
        self.assertNotIn('script',profit.card([p]))

    def test_stress_pattern_and_gate(self):
        rows=[c.offer(o.skin(s,w),w,'W',2.5) for s,w in zip(
            'FFFFGTDEBL',[.46,.47,.48,.49,.39,.26,.23,.40,.21,.405])]
        self.assertFalse(c.search(rows,BIDS))  # normalized mean above 0.3795
        rows[5]=c.offer('T',.20,'W',2.5)
        p=profit.pick(c.search(rows,BIDS))
        self.assertEqual(p['mix'],'F4 M2 K4')
        self.assertTrue(p['pass_model'])
        self.assertFalse(c.search(rows,dict(BIDS,K1=[]))[0]['pass_model'])
        with self.assertRaises(ValueError):
            o.skin('B',.4)
        with self.assertRaises(ValueError):
            o.skin('E',.3)

    def test_low_cortex_does_not_abort_other_mixes(self):
        rows=[c.offer(tag,.151+j*.001,'W',1.) for j,tag in enumerate('SSSSSMMMMM')]
        self.assertEqual(c.search(rows,BIDS),[])
        rows.extend(c.offer('F',.51+i*.001,'W',3.) for i in range(4))
        self.assertTrue(c.search(rows,BIDS))

    def test_new_c5_names_require_identity(self):
        import threading
        d=dict(productId=123,delivery=1,price='12.20',assetInfo=dict(floatWear=.29,paintIndex=1046,assetId=7))
        with patch.object(o,'c5page',return_value=[d]):
            self.assertFalse(o.read_c5('dummy',{'T':'5'},threading.Event()))
            d['marketHashName']=c.CATALOG['T']
            self.assertEqual(o.read_c5('dummy',{'T':'5'},threading.Event())[('123','7')],('T',.29,12.2))

    def test_preflight_and_redaction(self):
        t=Tape()
        with TemporaryDirectory() as d,patch('prepare314.load',return_value={}),patch('speed314.mass_info') as m:
            events=[]
            def run(mode,folder):
                window.run(mode,'invisible','',{},c.FX,0,t.clock,lambda *a:events.append(a),
                           folder=folder,tracking=True)
                return events[-2][-1]
            self.assertIn('未联网',run(12,Path(d)))
            self.assertEqual(list(Path(d).iterdir()),[])
            bad=Path(d)/'blocked'
            bad.touch()
            self.assertIn('PATH',run(10,bad))
            m.assert_not_called()
            for cls,kind in [(socket.gaierror,'DNS'),(ssl.SSLError,'TLS'),
                             (ConnectionError,'CONNECT'),(TimeoutError,'TIMEOUT'),
                             (RuntimeError,'LOCAL')]:
                m.side_effect=cls('invisible')
                out=run(10,Path(d))
                self.assertIn(kind,out)
                self.assertIn('预搜',out)
                self.assertNotIn('invisible',out)
            self.assertFalse(list(Path(d).glob('check*')))
            self.assertIn('ACCESS',health314.explain(PermissionError('invisible'),'预检'))

    def test_repriced_after_depth_loss_still_renders(self):
        initial=rr.review(sample(),c.FX,0)
        raw=sample()
        raw['bids']=dict(BIDS,M0=[32000,30000])
        raw['counts']['M0']=[0,2]
        new=rr.review(raw,c.FX,0,initial['analysis']['best'])
        self.assertIsNone(new['analysis']['last_repriced']['peak'])
        self.assertIn('原十件重估',rr.page([initial,new],c.FX,0))

    def test_reverse_usd(self):
        import price314
        self.assertEqual(price314.parse('G,0.39,market'),('G',.39,'Market'))
        anchor,scale=price314.template('T',.28,'Market',7.)
        self.assertEqual(scale,1000)
        self.assertEqual(anchor(2689)[2],2689000)

    def test_missing_book_not_counted(self):
        s=sample()
        bids=dict(BIDS,M0=[32000,30000])
        r={'bids':bids}
        profit.compare(r,[c.offer(*x) for x in s['offers']],0,{})
        self.assertIsNone(r['sourcing']['all'])
