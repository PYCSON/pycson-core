"""Artificial requests only. Never needs a credential or network."""
from unittest import TestCase
from unittest.mock import patch, MagicMock
from threading import Event
import json
import urllib.parse
import width315 as w
import collect315 as c
import engine315 as e
from test315 import Clock


def sample():
    return dict(format='check315',kind='double',code='fowl',reason='checked',extra=0,
                started='2026-12-26T10:00:00+08:00',pass_seconds=[0,8,30,41],elapsed=58,
                rows=[[n,'W',.214+i*.002,5.] for n,count in [(w.P,6),(w.M,4)] for i in range(count)],
                book={n:[57.,56.,55.,52.] for n in w.B['outputs']},
                known={n:[] for n in w.B['outputs']},market_calls=0)


class TestWidth(TestCase):
    def test_zero_families(self):
        d=sample()
        z=w.score(d,0)['safe_third']
        self.assertAlmostEqual(z['net'][2],55*e.SELL-e.expense({'W':50}))
        self.assertEqual(z['mix']['Breakout'],0)
        self.assertIn('回本',w.view(d,0))
        reduction,goal,even,pair=w.cap(z,0)
        self.assertEqual(len(set(pair)),2)
        self.assertEqual(w.view(d,0).count("★ "),9)
        self.assertAlmostEqual(goal-even,1/(1+.05*21/365))
        self.assertAlmostEqual(goal*(1+.05*21/365)+e.expense({'W':10}),55*e.SELL+1)
        self.assertAlmostEqual(40*1.039*(1-reduction),goal)

    def test_no_reuse(self):
        d=sample()
        d['market_calls']=2
        d['rows'][0]=[w.P,'Market',d['rows'][1][2],4.]
        self.assertIsNone(w.score(d,0)['safe_third'])

    def test_no_phantom_third(self):
        d=sample()
        d['book'][next(n for n in d['book'] if 'Dragonfire' in n)]=[50.]
        self.assertIsNone(w.score(d,0)['safe_third'])
        d['kind']='archive'
        with self.assertRaises(ValueError):w.score(d,0)

    def test_query(self):
        r=MagicMock()
        r.status=200
        r.read.return_value=b'{"success":true}'
        with patch.object(w.http.client,'HTTPSConnection') as conn:
            conn.return_value.getresponse.return_value=r
            self.assertTrue(w.page('local',w.P,'a&b')['success'])
            self.assertEqual(conn.call_args.args[0],'api.waxpeer.com')
            method,path=conn.return_value.request.call_args.args
            self.assertEqual((method,path.split('?')[0]),('GET','/v2/get-items-list'))
            q=urllib.parse.parse_qs(path.split('?')[1])
            self.assertEqual(q['cursor'],['a&b'])
            self.assertEqual(q['limit'],['100'])
            self.assertEqual(q['exterior'],['FT'])
            r.status=429
            r.getheader.return_value='2'
            with self.assertRaises(c.wx.Limited):w.page('local',w.M,None)

    def test_no_loop(self):
        pace=MagicMock()
        data=dict(success=True,items=[dict(name=w.M,item_id=555555)],has_more=True,next_cursor='same')
        with patch.object(w,'page',return_value=data) as spy:
            with self.assertRaises(c.wx.Problem):w.discover('local',{},pace)
            self.assertEqual(spy.call_count,3)

    def test_dual_check(self):
        d=sample()
        clk=Clock()
        ids={str(10123+i):n for i,(n,*_) in enumerate(d['rows'])}
        records=[dict(name=n,item_id=i,float=r[2],price=5000,delivery='instant')
                 for (i,n),r in zip(ids.items(),d['rows'])]
        stored=[]
        def page(key,name,cursor):
            seq=[dict(x,price=1) for x in records if x['name']==name]
            seq.extend([dict(name=name,item_id='95071',unlock_at='hold'),
                        dict(name='other',item_id='95072')])
            return dict(success=True,items=seq,has_more=not cursor,next_cursor='private_cursor')
        def read(key,params,refs,lookup):
            if refs:
                self.assertEqual(set(refs),set(ids))
                stored.append(1)
                if len(stored)==1:return records
                return [dict(x,price=5100) for x in records]
            if params.get('own'):return []
            return [dict(id=8000+10*i+j,name=n,price=57000-j,by='user'+str(j),
                         filters=None,filled=0,amount=1,game='csgo')
                    for i,n in enumerate(d['book']) for j in range(4)]
        with patch.object(w,'page',page),patch.object(c.w,'discover',return_value={}), \
             patch.object(c.wx,'request_once',read),patch.object(c,'time',clk), \
             patch.object(c.obs,'time',clk),patch.object(c.wx,'time',clk):
            z=c.capture('fowl','example','',0.,lambda _:None,clk,True,True)
        self.assertEqual((z['wx_calls'],z['kind'],len(stored)),(9,'double',2))
        self.assertEqual(z['width']['P90']['new'],6)
        self.assertEqual(z['width']['MP7']['new'],4)
        self.assertTrue(all(v[-1]==5.1 for v in z['rows']))
        self.assertIn('扩搜',w.view(z,0.))
        for secret in ('private_cursor','example','user0','10123','item_id'):
            self.assertNotIn(secret,json.dumps(z))

    def test_cancel(self):
        stopped=Event()
        stopped.set()
        pace=c.Meter(lambda _:None,stopped)
        with patch.object(w,'page') as spy:
            with self.assertRaises(c.wx.Problem):w.discover('local',{},pace)
            spy.assert_not_called()
        with self.assertRaises(ValueError):
            c.capture('djinn','test','',0.,lambda _:None,stopped,True,True)
