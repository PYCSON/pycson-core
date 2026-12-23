"""Deterministic offline checks. No key, network or trading actions."""
import csv
import gzip
from itertools import combinations, product
import json
from pathlib import Path
import random
import tempfile
import threading
import unittest
from unittest.mock import patch

import core314 as c
import observe314 as o
import report314 as r
import window314 as ui

T = 1798014200
BIDS = {s+str(i):[147000,146000,145000] for s in c.NAMES for i in range(2)}


def feed(n=5):
    return [['F',.478+.001*i,'W',14.3] for i in range(n)] + [
            ['M',.197+.001*i,'W',3.5] for i in range(n)]


def sample(n=5):
    return dict(clock=[T,T+8,T+38,T+49],offers=feed(n),c5=False,searched=n*2,
                seen=[2*n]*2,bids=BIDS,distinct={s:[] for s in BIDS},counts={s:[0,3] for s in BIDS})


def order(i, p, actor=None):
    return dict(id=i, name=c.BOOKS[0], game='csgo', price=p, amount=20,
                filled=0, by=actor, filters=None)


class Test(unittest.TestCase):
    def test_match_own_and_volume(self):
        a = [order(i,11000-i) for i in range(10)]
        a[2]['filters'] = {'float_min':.1}
        a[4]['filled'] = 20
        a += [a[0]]
        b = [dict(x) for x in a if x['id']!=1]
        b[4]['price'] = 40
        t, u, v = o.orderbook(a,b,{3})
        self.assertEqual(t['F0'],[10994,10993,10992])
        self.assertFalse(u['F0'])
        self.assertEqual(v['F0'],[0,5])

    def test_same_buyer(self):
        a = [order(1,60000,'a'),order(2,50000,'a'),order(3,45000,'b')]
        t,u,_ = o.orderbook(a,a,set())
        self.assertEqual(t['F0'], [60000,50000,45000])
        self.assertEqual(u['F0'], [60000,45000])

    def test_duplicate(self):
        arr = [c.offer(*x) for x in feed()]
        arr.append(c.offer('M',.1970000001,'BUFF',15))
        self.assertEqual(len(c.pool(arr)),10)
        self.assertEqual(len(c.pool(arr[:-2]+[arr[-1]])),9)
        self.assertEqual(c.search(arr[:-2]+[arr[-1]],BIDS),[])

    def test_disjoint_and_strict(self):
        e = r.review(sample(10),c.FX,0)
        a=e['analysis']
        self.assertIsNone(a['known_only_same_plan'])
        self.assertTrue(a['passing'])
        self.assertFalse(set(x[0] for x in a['best']['items']) & set(x[0] for x in a['reserve']['items']))
        self.assertEqual(r.stats([e,e])['disjoint_greedy'],1)
        h=r.review(sample(10),c.FX,0,a['best'])['analysis']
        self.assertEqual(h['last_same_venue'],10)
        self.assertEqual(h['last_repriced']['net'],a['best']['net'])

    def test_missing(self):
        v=sample()
        v['bids']=dict(BIDS,F0=[1000])
        v['counts']['F0']=[0,1]
        x=r.review(v,c.FX,0)['analysis']
        self.assertEqual((x['feasible'],x['covered'],x['best']), (1,0,None))

    def test_exact_cost_and_extra(self):
        u=[c.offer(*x) for x in feed()]
        basic=89*c.BUY+.99+c.SITE
        self.assertAlmostEqual(c.full_cost(u),basic)
        v=u[:-1]+[c.offer('M',.201,'UU',3.5*c.FX)]
        self.assertAlmostEqual(c.full_cost(v,1),basic+c.SITE+c.RESIDUAL*(5-1.03*3.5)+1,places=5)
        self.assertFalse(c.search(u,BIDS,400)[0]['pass_model'])

    def test_bruteforce(self):
        rng=random.Random(314)
        for _ in range(10):
            rows=[]
            for s in 'FFFFFMMMMMZZAA':
                w=rng.uniform(.45,.6) if s=='F' else rng.uniform(.22,.37)
                rows.append(c.offer(s,w,'W',rng.uniform(2,7)))
                if rng.random()<.28:
                    rows.append(c.offer(s,w,'UU',rng.uniform(14,35)))
            d = c.pool(rows)
            brute={}
            for subset in combinations(d.values(),10):
                for v in product(*(z.values() for z in subset)):
                    if sum(x[3] for x in v)>=c.MAX_SUM:
                        continue
                    plan=c.assess(v,BIDS)
                    brute[plan['mix']]=min(brute.get(plan['mix'],1e9),plan['cost'])
            out=c.search(rows,BIDS)
            self.assertEqual(set(brute),{b['mix'] for b in out})
            for plan in out:
                self.assertAlmostEqual(plan['cost'],brute[plan['mix']],places=7)

    def test_low_high_and_limits(self):
        u=[c.offer('F',.7+.001*i,'W',10) for i in range(6)]
        u+=[c.offer('M',.18+.001*i,'W',3) for i in range(4)]
        self.assertFalse(c.search(u,BIDS))
        with self.assertRaises(c.Exhausted):
            c.search(u,BIDS,budget=0)
        for w in [float('nan'),0,.44,1.2]:
            with self.assertRaises(ValueError):
                c.offer('F',w,'W',10)
        with self.assertRaises(ValueError):
            o.skin('M',.4)
        self.assertEqual(o.skin('P',.4),'M')

    def test_six_and_probe(self):
        names='FFFFMMZSKH'
        v=[.67391,.66197,.66679,.65088,.18124,.19484,.152,.21789,.17302,.07234]
        rows = [c.offer(s,w,'W',4) for s,w in zip(names,v)]
        plan=c.search(rows,BIDS)[0]
        self.assertEqual(plan['mix'],'F4 M2 Z1 A1 K1 H1')
        self.assertAlmostEqual(plan['net'][2],145*c.SELL-plan['cost'])
        self.assertAlmostEqual(c.frozen_probe(BIDS)['net'][2],145*c.SELL-89.25223875081369)
        small=dict(BIDS,H1=[])
        self.assertIsNone(c.frozen_probe(small)['net'][2])
        self.assertFalse(c.audit(rows,small)['best'])
        self.assertFalse(c.audit([],BIDS)['best'])

    def test_manual_to_html(self):
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)
            snap=sample()
            snap['offers'].pop(0)
            src=r.write(folder,'run',[r.review(snap,c.FX,0)],c.FX,0)
            path=folder/'inputs.csv'
            path.write_text(o.COLUMNS+'\n1,BUFF,F,'+o.label(T)+',85,0.4780000001,'+
                            o.label(T+45)+',86,0.4780000001\n')
            runs=r.replay(src,path,c.FX,0)
            self.assertEqual(r.stats(runs)['joint_positive_uses_cn'],1)
            self.assertIn('BUFF',r.page(runs,c.FX,0))
            self.assertIsNone(runs[0]['analysis']['wax_only'])
            self.assertEqual(len(runs[0]['analysis']['best']['items']),10)

    def test_cancel(self):
        stop=threading.Event()
        stop.set()
        with patch.object(o.wx,'request_once') as net:
            with self.assertRaises(o.wx.Problem):
                o.observe('mock',lambda x:None,stop,{})
            net.assert_not_called()

    def test_csv(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'file.csv'
            def save(a,b,wear='0.602387555'):
                with path.open('w',newline='')as f:
                    f.write(o.COLUMNS+'\n')
                    csv.writer(f).writerow([1,'BUFF','F',o.label(a),105,wear,o.label(b),107,wear])
                return o.manual(path,[sample()])
            self.assertEqual(save(T+2,T+41)[0][0][3],107)
            for a,b in [(T+24,T+48),(T-160,T+40),(T,T+36)]:
                with self.assertRaises(ValueError):
                    save(a,b)
            with self.assertRaises(ValueError):
                save(T,T+39,'0.5')
            for clock in [[T,T+3,T+35,T+181],[T,T+8,T+12,T+80]]:
                with self.assertRaises(ValueError):
                    o.validate(clock)

    def test_c5(self):
        from unittest.mock import MagicMock
        conn=MagicMock()
        h=conn.getresponse.return_value
        h.status=200
        h.getheader.return_value='gzip'
        d=dict(productId='123',delivery=1,price='107.50',assetInfo=dict(floatWear=.603,paintIndex=1463,assetId=5))
        raw=json.dumps(dict(success=True,data=dict(list=[d]))).encode()
        h.read.return_value=gzip.compress(raw)
        with patch('observe314.http.client.HTTPSConnection',return_value=conn)as x:
            result=o.read_c5('mock',{'F':'7'},threading.Event())
            self.assertEqual(x.call_args.args[0],'openapi.c5game.com')
            self.assertEqual(conn.request.call_args.args[0],'POST')
            self.assertEqual(o.c5result(result,result),[['F',.603,'C5',107.5]])
            self.assertEqual(o.c5result(result,{}),[])
            h.status=302
            with self.assertRaises(o.wx.Problem):
                o.c5page('mock',7)

    def test_collection(self):
        def fake(k,params=None,ids=None,lookup=None):
            self.assertEqual(k,'private-local')
            if lookup:
                return [dict(item_id=5,name=lookup,float=.51)] if lookup==c.NAMES['F'] else []
            if ids:
                return [dict(item_id=5,name=c.NAMES['F'],float=.51,price=12000,delivery='instant')]
            return [order(1,50000)] if params.get('own') else [order(i,50000-i) for i in range(1,6)]
        clock=[T]
        def fake_pause(_,duration,*args):
            if duration>0:
                clock[0]+=duration
        with patch.object(o.wx,'request_once',side_effect=fake),patch.object(o.Spaced,'pause',fake_pause), \
             patch('observe314.time.time',side_effect=lambda:clock[0]), \
             patch('observe314.time.monotonic',side_effect=lambda:clock[0]):
            res=o.observe('private-local',lambda x:None,threading.Event(),{})
            self.assertEqual(res['bids']['F0'],[49998,49997,49996])
            self.assertEqual(res['offers'],[['F',.51,'W',12]])
            self.assertNotIn('private-local',json.dumps(res))

    def test_publish_and_fail(self):
        with tempfile.TemporaryDirectory() as f:
            folder=Path(f)
            outputs=[]
            emit=lambda event,v:outputs.append((event,v))
            with patch.object(ui,'observe',return_value=sample()):
                ui.run(0,'secret-mock','',{},c.FX,0,threading.Event(),emit,folder=folder)
            path=next(folder.glob('check314*.json'))
            self.assertNotIn('secret-mock',path.read_text())
            self.assertNotIn('secret-mock',path.with_suffix('.html').read_text(encoding='utf8'))
            self.assertEqual(len(r.replay(path,None,c.FX,0)),1)
            with patch.object(ui,'observe',side_effect=o.wx.Limited(350)):
                ui.run(0,'secret-mock','',{},c.FX,0,threading.Event(),emit,folder=folder)
            self.assertIn('350',str(outputs))
            self.assertEqual(len(list(folder.glob('*.json'))),1)

if __name__=='__main__':
    unittest.main()
