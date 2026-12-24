"""Offline differential, validation and transport tests for 3.14.7."""
from itertools import combinations, product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import bundle314 as b
import collector as wx
import core314 as c
import market314 as m
import report314 as rr
import window314 as ui
from test314 import BIDS,T,sample
from test_procure314 import RotationTape


def packet():
    return dict(success=True,currency='USD',data={c.CATALOG['E']:[
        dict(id=541337700,price='1736',instance=0,source='STEAM',
             extra=dict(asset='87652131987654',float='0.406888921021',percent_success='90.00'),
             **{'class':75121})]})


def first(data):
    return next(iter(data['data'].values()))[0]


def pool():
    rows = []
    for i,tag in enumerate('MMTTZZZABKHS'):
        w = {'A':.18,'H':.135}.get(tag,.259)+i*.001
        rows.append(c.offer(tag,w,'W',3.1+i*.08))
        if i in (1,4,7,9):
            rows.append(c.offer(tag,w,'Market',2.49+i*.05))
    rows.append(c.offer('F',.5,'W',.02))
    return rows


class Bundle(unittest.TestCase):
    def test_exhaustive_pins(self):
        rows = pool()
        for k in range(4):
            pins = tuple([c.offer('M',.26,'Market',1.4),c.offer('A',.187,'BUFF',8),
                          c.offer('B',.31,'W',.5)][:k])
            pinned = {x[0] for x in pins}
            result = b.solve(rows,BIDS,.3,pins)
            self.assertTrue(result['complete'])
            best = result['best']
            self.assertTrue(pinned<={x[0] for x in best['items']})
            self.assertNotIn('F',best['mix'])
            available = c.pool(x for x in rows if x[0] not in pinned and x[0][0]!='F')
            value = -1e9
            for bunch in combinations(available.values(),10-k):
                for picks in product(*(g.values() for g in bunch)):
                    p = c.assess(pins+picks,BIDS,.3)
                    value = max(value,b.margin(p))
            self.assertAlmostEqual(b.margin(best),value)
            self.assertEqual(result['replaced'],min(k,2))

    def test_invalid_duplicates_missing(self):
        for spec in ['F,.52,X,1','D,.2,X,.01;D,.2,W,1','P,.2,UU,1','M,.23,W,nan',
                     'M,.25,W,2;'*3+'M,.31,W,1']:
            with self.assertRaises(ValueError):
                b.parse(spec,6)
        pins = b.parse('T,0.21,Market,1.7；D,0.22,UU,12',6)
        self.assertEqual(pins[1][2],2_000_000)
        self.assertFalse(b.solve(pool(),dict(BIDS,K1=[200]),0,pins)['complete'])
        self.assertFalse(b.solve(pool(),BIDS,0,budget=1)['complete'])

    def test_cut_and_remove(self):
        r = sample()
        b.attach(r,pool(),0)
        d = r['independent']
        self.assertGreater(d['hits'],0)
        self.assertEqual(d['paired'],4)
        self.assertGreater(b.margin(d['best']),b.margin(d['fallback']['best']))
        self.assertIsNone(d['known_third'])
        self.assertIn('移除',b.card(r))

    def test_detect_then_pin(self):
        rows = [c.offer('M',.25+.001*j,'W',p) for j,p in
                enumerate([1.,1.1,1.2,1.25,2.,2.5,2.6,3.])]
        rows += [c.offer('Z',.18+.001*j,'W',2.5) for j in range(5)]
        rows += [c.offer('M',.25,'Market',1.4),c.offer('F',.52,'W',.05)]
        r=sample()
        b.attach(r,rows,0,{rows[1][0]:1_300_000})
        locks=r['independent']['locks']
        self.assertEqual(len(locks),3)
        self.assertIn('prior',locks[1]['reason'])
        self.assertIn('cross',locks[0]['reason'])
        self.assertIn('peer',locks[2]['reason'])
        for j,x in enumerate(locks,1):
            self.assertEqual(len(x['pins']),j)
            self.assertTrue(set(x['pins'])<=set(x['best']['items']))

    def test_upper_bound_is_necessary(self):
        rows = pool()
        caps = b.limits(rows,BIDS,.45)
        for k in range(1,4):
            pins = tuple(c.offer('T',.23+.001*j,'UU',12.5) for j in range(k))
            plan = b.solve(rows,BIDS,.45,pins)['best']
            total = sum(x[2] for x in pins)/c.UNIT
            self.assertGreaterEqual(caps[str(k)]['free_third'],plan['net'][2]+c.BUY*total)
            self.assertGreaterEqual(caps[str(k)]['max_total'],b.margin(plan)/c.BUY+total)
        self.assertFalse(b.limits([],BIDS,0))

    def test_lower_wear_unresolved(self):
        rows = [c.offer(s,.1501+i*.00001,'W',2) for i,s in enumerate('MMMMMZZZZZ')]
        result = b.solve(rows,BIDS,0)
        self.assertFalse(result['complete'])
        self.assertIsNone(result['best'])


class Market(unittest.TestCase):
    clock = [T,T+12,T+37,T+50]

    def pair(self,p,delay=1):
        return m.pair(self.clock,[(T,T+2,T+delay,T+9,m.parse(packet())),
                                  (T+38,T+39,T+38,T+42,m.parse(p))])

    def test_price_identity(self):
        p = packet()
        first(p)['price']='2010'
        items,info = self.pair(p)
        self.assertEqual(items,[['D',.406888921021,'Market',2.01]])
        self.assertEqual(info['kept'],1)
        with self.assertRaisesRegex(wx.Problem,'MARKET_CLOCK'):
            self.pair(p,6)
        for field,value in [('id',882319),('class',234),('source','ALFASKIN'),
                            ('instance',509),('price','1.90'),('price',False)]:
            p=packet()
            first(p)[field]=value
            self.assertEqual(self.pair(p)[0],[])
        for field,value in [('asset','1987'),('percent_success','89.9'),
                            ('float','0.416888921021'),('float','0.30999999111')]:
            p=packet()
            first(p)['extra'][field]=value
            self.assertEqual(self.pair(p)[0],[])
        p=packet()
        next(iter(p['data'].values())).append(first(p))
        self.assertFalse(m.parse(p))
        for bad in [dict(p,currency='RUB'),dict(p,success=False)]:
            with self.assertRaises(wx.Problem):
                m.parse(bad)

    def test_no_foreign_native_data(self):
        items,info = self.pair(packet())
        r=sample()
        r['offers'].extend(items)
        r['clock']=self.clock
        with self.assertRaises(ValueError):
            rr.review(r,c.FX,0)
        r['market']=dict(info,unverified='not-for-report')
        self.assertNotIn('not-for-report',json.dumps(rr.review(r,c.FX,0)))
        info['passes'][1][0]+=12
        with self.assertRaises(ValueError):
            rr.review(r,c.FX,0)

    def test_request_and_errors(self):
        with patch('market314.http.client.HTTPSConnection') as conn:
            response=conn.return_value.getresponse.return_value
            response.status=200
            response.getheader.return_value='0'
            response.read.return_value=json.dumps(packet()).encode()
            self.assertEqual(len(m.read('local-example')[2]),1)
            self.assertEqual(conn.call_args.args[0],'market.csgo.com')
            method,url=conn.return_value.request.call_args.args
            self.assertEqual(method,'GET')
            self.assertEqual(urlsplit(url).path,m.PATH)
            self.assertEqual(set(parse_qs(urlsplit(url).query)['list_hash_name[]']),set(m.NAMES))
            self.assertNotIn(c.CATALOG['F'],m.NAMES)
            response.status=429
            with self.assertRaisesRegex(wx.Problem,'^MARKET_HTTP_429$'):
                m.read('local-example')
            response.status=200
            response.getheader.return_value='4'
            with self.assertRaisesRegex(wx.Problem,'MARKET_SCHEMA'):
                m.read('local-example')

    def test_seven_rotation_and_local_rebalance(self):
        t=RotationTape()
        with TemporaryDirectory() as folder,t.offline(),patch('prepare314.load',return_value={}), \
             patch.object(m,'fetch',side_effect=lambda k:packet() if k=='local-market' else None) as mock:
            events=[]
            where=Path(folder)
            def emit(*args):
                events.append(args)
            ui.run(11,'local-wax','',{},c.FX,0,t.clock,emit,folder=where,tracking=True,market_key='local-market')
            self.assertEqual(mock.call_count,14,events[-2:])
            self.assertEqual(len(t.calls),42)
            src=next(where.glob('check314*.json'))
            text=src.read_text(encoding='utf8')
            data=json.loads(text)
            self.assertEqual(len(data['rounds']),7)
            self.assertEqual(data['independent_summary']['market_paired'],7)
            self.assertTrue(all(r['market']['kept']==1 for r in data['rounds']))
            ui.run(8,'','',{},c.FX,0,t.clock,emit,src=src,folder=where,tracking=True,
                   query='T,.22,Market,1.2;D,.24,BUFF,10;M,.27,W,1.5')
            self.assertEqual(mock.call_count,14)
            self.assertEqual(len(t.calls),42)
            out=json.loads(next(where.glob('replay314*.json')).read_text(encoding='utf8'))
            self.assertNotIn('hypothetical',data['rounds'][-1])
            self.assertEqual(data['independent_summary'],out['independent_summary'])
            end=out['rounds'][-1]
            self.assertEqual(len(end['hypothetical']['pins']),3)
            self.assertEqual(end['independent'],data['rounds'][-1]['independent'])
            for p in where.iterdir():
                for bad in ['local-market','local-wax','87652131987654','541337700']:
                    self.assertNotIn(bad,p.read_text(encoding='utf8')+str(events))

    def test_refuse_key_reuse_and_preserve_prior_round(self):
        t=RotationTape()
        with TemporaryDirectory() as folder,t.offline(),patch('prepare314.load',return_value={}), \
             patch.object(m,'fetch',side_effect=[packet(),packet(),wx.Problem('MARKET_HTTP_429')]) as mock:
            events=[]
            def run(k):
                ui.run(11,'local-wax','',{},c.FX,0,t.clock,lambda *args:events.append(args),
                       folder=Path(folder),tracking=True,market_key=k)
            run('local-wax')
            self.assertEqual(mock.call_count,0)
            self.assertFalse(t.calls)
            run('local-second')
            self.assertIn('MARKET_HTTP_429',events[-2][1])
            src=next(Path(folder).glob('check314*.json'))
            self.assertEqual(len(json.loads(src.read_text(encoding='utf8'))['rounds']),1)
