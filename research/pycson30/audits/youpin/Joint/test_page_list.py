"""Only synthetic, in-memory data. No network, user files or browser required."""
import asyncio
from email.message import Message
from email.utils import formatdate
import json
import unittest
from unittest.mock import patch, MagicMock

from . import page_list as p


def orders(i=1):
    return [dict(commodityName=p.NAMES[i], templateId=p.IDS[i], purchasePrice=price,
                 userId=9234567890123456700+j, purchaseNo=str(8123456789012345000+j),
                 surplusQuantity=1, minAbrade='0.15', maxAbrade='0.38')
            for j,price in enumerate([90,85,85,80,75,70])]


def payload(rows):
    return json.dumps(dict(code=0,data=dict(responseList=rows))).encode()


def match(rows,other=None,i=1):
    a=p.decode(i,payload(rows))[1]
    b=p.decode(i,payload(other if other is not None else rows[::-1]))[1]
    return p.compare(a,b)


def materials():
    return [[[str(1000*i+j),w+j,499,True] for j in range(n)]
            for i,w,n in ((0,2010,3),(1,3910,7))]


class PageListTest(unittest.TestCase):
    def test_shape_and_echo(self):
        r=orders()
        r[0].pop('userId')
        r[1].update(userId=' ')
        r[2].update(userId=True)
        r[3].update(userId=r[4]['purchaseNo'])
        r[4].update(surplusQuantity=0)
        r[5].update(surplusQuantity=25)
        page,_=p.decode(1,payload(r))
        self.assertEqual(page['user'],dict(missing=1,empty=1,other=1,numeric=3))
        self.assertEqual(page['filtered_user']['numeric'],2)
        self.assertEqual((page['accounts'],page['echoes']),(1,1))
        self.assertEqual(match(r)[0]['numeric_accounts'],1)

    def test_missing_order_cannot_price(self):
        r=orders()
        for x in r:
            x.pop('purchaseNo')
        out,_=match(r)
        self.assertEqual((out['repeat_accounts'],out['order_accounts'],out['high_accounts']),(6,0,4))

    def test_volume_and_changed_order(self):
        for delta in [dict(surplusQuantity=0),dict(purchaseNum=3,supplyQuantity=1),
                      dict(surplusQuantity=1000),dict(remainingQuantity=1),
                      dict(userId='111'),dict(purchaseNo='222'),dict(purchasePrice=91),
                      dict(abradeText='PRIVATE'),dict(buyerId=111),dict(surplusQuantity=2)]:
            b=orders()
            b[0].update(delta)
            self.assertEqual(match(orders(),b)[0]['order_accounts'],5)
        b=orders()
        b[0]['purchaseNo']=b[1]['purchaseNo']
        self.assertEqual(match(b)[0]['order_accounts'],4)

    def test_terms_and_coverage(self):
        for delta in [dict(status='cancelled'),dict(fadeText='x'),dict(conditions=['x']),
                      dict(abradeText='0.16-0.18'),dict(minAbrade=None),dict(unknownFlag=1)]:
            b=orders()
            b[0].update(delta)
            self.assertEqual(match(b)[0]['numeric_accounts'],5)

    def test_high_tie_cross_account_and_guarded_ten(self):
        m=materials()
        def case(r):
            books=[match(r if i==1 else orders(i),i=i)[1] for i in range(4)]
            return p.joint([m]*3,p.obs.anchor(m),books)
        a=case(orders())
        self.assertEqual(a['high_four_and_all_five'],1)
        b=orders()
        b[2]['userId']=b[0]['userId']
        c=case(b)
        self.assertEqual(c['m4_high_four_pairs'],0)
        self.assertEqual(c['conditional_limit']['supported_pairs'],1)
        def price(x):
            return x['conditional_limit']['limits']['stage']['gross234_cny']
        self.assertEqual(price(a),[85,80,75])
        self.assertEqual(price(c),[83.25,78.25,73.25])
        b[3]['maxAbrade']='0.18'
        self.assertEqual(case(b)['product_support'],[1,0,1,1])

    def test_projected_fields_only(self):
        # A projection with account, price, surplus and text carries no numeric order evidence.
        rows=orders()
        for r in rows:
            for k in ('purchaseNo','minAbrade','maxAbrade','templateId'):
                r.pop(k)
            r.update(abradeText='PRIVATE',fadeText=None,autoReceived=True,isRankFirst=False)
        summary,_=p.decode(1,payload(rows))
        self.assertEqual(summary['filtered_wear'],{'text_terms':6})
        out,_=match(rows)
        self.assertEqual((out['high_accounts'],out['high_order_accounts'],out['numeric_accounts']),(4,0,0))
        self.assertNotIn('PRIVATE',json.dumps([summary,out]))

    def test_conflicts(self):
        for raw in (payload(orders(0)),b'{"code":0,"code":0}',b'{"code":false}',
                    b'{"code":0,"data":{"purchaseOrderResponseList":[]}}'):
            with self.assertRaises(p.obs.Stop):
                p.decode(1,raw)

    def test_request_is_fixed_reject_cache_redirect(self):
        for status,age in ((200,'0'),(302,'0'),(403,'0'),(429,'0'),(200,'2')):
            response=MagicMock(status=status)
            response.headers=Message()
            for k,v in [('Date',formatdate(usegmt=True)),('Content-Type','application/json'),('Age',age)]:
                response.headers[k]=v
            response.read.return_value=payload(orders())
            with patch.object(p,'HTTPSConnection') as con:
                conn=con.return_value
                conn.getresponse.return_value.__enter__.return_value=response
                if status==200 and age=='0':
                    self.assertEqual(p.fetch(1)[1],payload(orders()))
                else:
                    with self.assertRaises(p.obs.Stop):
                        p.fetch(1)
                con.assert_called_once_with(p.HOST,timeout=5)
                conn.request.assert_called_once()
                method,path,body,headers=conn.request.call_args.args
                self.assertEqual((method,path),('POST',p.PATH))
                self.assertEqual(json.loads(body),dict(pageIndex=1,pageSize=100,showMaxPriceFlag=False,templateId=109937))
                self.assertEqual(set(headers),{'Content-Type','Accept'})
                conn.close.assert_called_once()

    def test_stop_first_denial_or_stale(self):
        for stamp,status in [('Sun, 06 Nov 1994 08:49:37 GMT','date_conflict'),('bad','invalid_date')]:
            with patch.object(p,'fetch',return_value=(stamp,payload(orders()))) as fetch:
                out=asyncio.run(p.run())
                self.assertEqual(out['status'],status)
                fetch.assert_called_once_with(1)
                self.assertNotIn('repeat',out)
        with patch.object(p,'fetch',side_effect=OSError('PRIVATE')) as fetch:
            out=asyncio.run(p.run())
            self.assertEqual(out['status'],'network_or_tls')
            self.assertNotIn('PRIVATE',json.dumps(out))
            fetch.assert_called_once_with(1)

    def test_full_batch(self):
        calls=[]
        def read(i):
            calls.append(i)
            return formatdate(usegmt=True),payload(orders(i))
        async def material(_,i):
            now=p.obs.now()
            return [now,now],materials()[i]
        async def frame(_,i,origin):
            return materials()[i]
        with patch.object(p,'fetch',read),patch.object(p.obs,'material',material), \
                patch.object(p.obs,'watch_frame',frame):
            out=asyncio.run(p.run([None,None]))
        self.assertEqual(calls,[1,0,2,3]*2)
        self.assertEqual(out['status'],'joint_diagnostic',out)
        self.assertEqual(out['checks'],[[2,6]]*3)
        self.assertEqual(out['ten']['high_four_and_all_five'],1)
        for j,w in enumerate(out['material_watch']):
            self.assertTrue(w['completed'])
            self.assertGreater(len(w['samples']),4)
            for a,b in out['stages'][2*j+1]:
                self.assertLess(w['samples'][0][1],a)
                self.assertGreater(w['samples'][-1][0],b)
        self.assertEqual(out['eligible_windows'],0)
        self.assertFalse(out['locked'])
        for s in ('923456789012','812345678901','commodityName','userId','purchaseNo'):
            self.assertNotIn(s,json.dumps(out))


class WatchTests(unittest.TestCase):
    def exercise(self,change):
        # One interruption only while the simulated request is in flight.
        history=[materials()]
        pins=p.obs.anchor(history[0])
        active=False
        released=False
        async def wave():
            nonlocal active,released
            try:
                active=True
                await asyncio.sleep(.32)
                return 'done'
            finally:
                active=False
                released=True
        async def sample(_,i,origin):
            rows=materials()[i]
            if active and i==1:
                change(rows)
            return rows
        out={}
        try:
            with patch.object(p.obs,'watch_frame',sample):
                result=asyncio.run(p.obs.watched([None,None],pins,history,out,[[1,2],[3,4]],wave))
            self.assertEqual(result,'done')
        finally:
            self.assertTrue(released)
            self.assertFalse(active)
            self.assertTrue(all(len(r)==4 for r in out['material_watch'][0]['samples']))
        self.assertTrue(out['material_watch'][0]['completed'])
        return p.obs.supplements(history+[materials(),materials()],pins)[0]['pairs']

    def test_returning_listing(self):
        for change in (lambda r:r.pop(0),lambda r:r[0].__setitem__(0,'9001'),
                       lambda r:r[0].__setitem__(1,4141),lambda r:r[0].__setitem__(2,501),
                       lambda r:r[0].__setitem__(3,False),lambda r:r[-1].__setitem__(1,r[0][1])):
            with self.subTest(change=change):
                with self.assertRaisesRegex(p.obs.Stop,'originals_interrupted'):
                    self.exercise(change)

    def test_restored_extra(self):
        self.assertEqual(self.exercise(lambda r:None),1)
        self.assertEqual(self.exercise(lambda r:r.pop()),0)

    def test_stale_document(self):
        class Frame:
            async def evaluate(self,*args):
                return {'origin':2,'rows':materials()[0]}
        with self.assertRaisesRegex(p.obs.Stop,'material_document_changed'):
            asyncio.run(p.obs.watch_frame(Frame(),0,1))

    def test_blind_gap_and_backward_clock(self):
        async def wave():
            self.fail('must not start a book')
        async def frame(_,i,origin):
            return materials()[i]
        for end,reason in [(1002,'watch_gap'),(0,'clock_step')]:
            with patch.object(p.obs,'watch_frame',frame),patch.object(p.obs,'now',side_effect=[1,end]):
                with self.assertRaisesRegex(p.obs.Stop,reason):
                    asyncio.run(p.obs.watched([None,None],p.obs.anchor(materials()),[],{},
                                              [[1,2],[3,4]],wave))
