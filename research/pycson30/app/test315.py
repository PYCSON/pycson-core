"""Deterministic fixtures only. Includes an independent small brute-force oracle."""
from itertools import combinations,product
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch
import json
import random
import engine315 as e
import collect315 as c
import window315 as ui


def fixture(n=1):
    rows=[]
    p=e.profile('djinn')
    for name,qty,w in zip(p['inputs'],[2,5,3],[.41,.20,.494]):
        for j in range(qty+n):
            rows.append([name,'W',w+j*.0001,7.+.1*j])
    return rows,{name:[100.,95.,90.] for name in p['outputs']}


class Match(TestCase):
    def setUp(self):
        self.rows,self.book=fixture()
        self.en=e.Engine('djinn',self.rows)

    def test_bounds(self):
        self.assertAlmostEqual(e.expense({'W':5.}),5*e.BUY+e.SITE+.99)
        for value in (.02,2.,4.999,5.,8.,20.):
            for fixed in ({'W':1.},{'Market':.5},{'Market':5.,'W':4.99}):
                spend=Counter(fixed)
                spend['W']+=value
                self.assertAlmostEqual(value,e.budget_for(fixed,'W',e.expense(spend,1.3),1.3))

    def test_brute(self):
        rng=random.Random(313)
        for _ in range(15):
            rows,book=fixture(2)
            for x in rows:
                x[2]+=rng.uniform(-.018,.018)
                x[3]=rng.randrange(7500,9150)/1000
            en=e.Engine('djinn',rows)
            for count in range(3):
                actual=en.quote(book,rows[:count])
                best=None
                for ns in en.mixes:
                    if ns[0]<count:continue
                    sets=[]
                    for k,n in enumerate(ns):
                        group=[x for x in rows[count:] if x[0]==en.names[k]]
                        sets.append(combinations(group,n-count if not k else n))
                    for a,b,g in product(*sets):
                        wear=(sum(x[2] for x in (*a,*rows[:count]))+
                              sum(x[2]/.4 for x in b)+sum((x[2]-.14)/.51 for x in g))/10
                        if .3705/.69<=wear<.3795/.70:
                            price=sum(x[3] for x in (*a,*b,*g,*rows[:count]))
                            best=price if best is None else min(price,best)
                self.assertEqual(best is None,actual['q1'] is None)
                if best is not None:self.assertAlmostEqual(actual['q1']['cost'],e.expense({'W':best}))

    def test_trim(self):
        rng=random.Random(20)
        for _ in range(40):
            lo=rng.randrange(0,80)
            hi=lo+rng.randrange(1,45)
            z=[(rng.randrange(15),rng.randrange(121),()) for _ in range(40)]
            keep=e.trim(z,lo,hi)
            for v in range(hi+1):
                def cheapest(seq):
                    return min((p for p,w,_ in seq if lo<=w+v<hi),default=None)
                self.assertEqual(cheapest(z),cheapest(keep))

    def test_fail_closed(self):
        with self.assertRaises(e.Budget):e.Engine('djinn',self.rows,limit=1).quote(self.book)
        for w in (False,float('nan'),.45,.25):
            with self.assertRaises(ValueError):self.en.quote(self.book,[[self.en.core,'W',w,7.]])
        with self.assertRaises(ValueError):self.en.quote(self.book,[self.rows[0]]*2)
        with self.assertRaises(ValueError):self.en.quote({n:[9.,10.] for n in self.book})
        with self.assertRaises(ValueError):self.en.quote(self.book,extra=-1)

    def test_distinct(self):
        a=self.en.quote(self.book)
        self.assertTrue(a['policy_pass'])
        self.assertFalse(a['diverse_pass'])
        self.assertTrue(self.en.quote(self.book,known=self.book)['diverse_pass'])
        self.book[next(iter(self.book))].pop()
        b=self.en.quote(self.book)
        self.assertIsNone(b['q3'])
        self.assertFalse(b['policy_pass'])
        self.assertEqual(b['action'],'missing')
        self.assertEqual(self.en.quote({})['action'],'missing')

    def test_id_site(self):
        other=[x[:] for x in self.rows]
        for x in other:x[1]='Market'
        en=e.Engine('djinn',self.rows+other)
        self.assertEqual(en.unique,len(self.rows))
        q=en.quote(self.book,other[:2])['q1']
        self.assertEqual(len({(n,w) for n,s,w,v in q['inputs']}),10)
        self.assertEqual({x[1] for x in q['inputs']},{'Market'})

    def test_crossing(self):
        cap=self.en.inverse(self.book,[.412,.414])['risk']['cap']
        for diff,expect in [(-.01,True),(.01,False)]:
            price=round((cap+diff)/2,3)
            a=self.en.quote(self.book,[[self.en.core,'W',v,price] for v in (.412,.414)])
            self.assertEqual(a['policy_pass'],expect)

    def test_two_sites(self):
        pair=[self.rows[0],list(self.rows[1])]
        pair[1][1]='Market'
        obj=self.en.quote(self.book,pair)['q1']
        cap=obj['caps']['first_one']
        sim=[[n,s,w,round(v*cap/14.1,3)] for n,s,w,v in pair]
        self.assertAlmostEqual(self.en.quote(self.book,sim)['q1']['net'][0],1.,places=2)

    def test_cache_and_focus(self):
        self.en.quote(self.book)
        self.assertFalse(self.en.refresh(self.rows[::-1]))
        self.rows[0][-1]=7.5
        self.assertTrue(self.en.refresh(self.rows))
        self.en.quote(self.book)
        self.assertEqual(self.en.builds,1)
        self.rows[-1][-1]=7.5
        self.en.refresh(self.rows)
        self.en.quote(self.book)
        self.assertEqual(self.en.builds,2)
        f=e.Engine('djinn',self.rows,focus=self.rows[-1][0])
        self.assertTrue(f.quote(self.book,[self.rows[-1]])['policy_pass'])
        self.assertEqual(f.quote(self.book)['q1']['cost'],self.en.quote(self.book)['q1']['cost'])

    def test_no_depth_from_file(self):
        d=dict(format='check315',code='djinn',rows=self.rows,book=self.book,known={},extra=0.,kind='archive')
        with self.assertRaises(ValueError):c.evaluate(d)
        d['book']={k:v[:1] for k,v in self.book.items()}
        d['review']=True
        engine,r=c.evaluate(d,cut=25)
        self.assertFalse(r['review'])
        self.assertIsNone(r['event']['q3'])
        self.assertIn('仅试算',ui.show(d,r,0))


class Clock:
    now=1_780_000_000.
    def time(self):return self.now
    monotonic=time
    def wait(self,t):self.now+=t
    def is_set(self):return False


class Snapshots(TestCase):
    def capture(self,price,full=False,empty=False,market=False):
        rows,book=fixture()
        clock=Clock()
        ids={str(i+10000):x[0] for i,x in enumerate(rows)}
        records=[dict(item_id=i,name=n,price=int(x[3]*1000),float=x[2],delivery='instant')
                 for (i,n),x in zip(ids.items(),rows)]
        orders=[dict(id=50000+10*i+j,game='csgo',name=n,price=price-j,by='hidden'+str(j),
                     filters=None,filled=0,amount=1) for i,n in enumerate(book) for j in range(4)]
        def read(key,params,refs,lookup):
            if refs:return [] if empty else records
            if params.get('own'):return orders[::4]
            return orders
        def parallel(key,p):
            return clock.time(),clock.time(),{}
        with patch.object(c.w,'discover',return_value=ids),patch.object(c.w,'parallel_book',parallel), \
             patch.object(c.wx,'request_once',read),patch.object(c,'time',clock), \
             patch.object(c.obs,'time',clock),patch.object(c.wx,'time',clock):
            return c.capture('djinn','example','other' if market else '',0.,lambda _:None,clock,full)

    def test_counts(self):
        bad=self.capture(10000)
        self.assertEqual((bad['wx_calls'],bad['kind'],bad['reason']),(3,'prefilter','nonpositive'))
        self.assertEqual(bad['elapsed'],8.)
        deep=self.capture(10000,True)
        self.assertEqual((deep['wx_calls'],deep['elapsed']),(6,41.))
        self.assertFalse(c.evaluate(deep)[1]['review'])
        none=self.capture(90000,empty=True)
        self.assertEqual((none['wx_calls'],none['reason']),(2,'unfilled'))

    def test_snapshot(self):
        d=self.capture(100000,market=True)
        self.assertEqual((d['wx_calls'],d['market_calls'],d['kind']),(6,2,'double'))
        self.assertTrue(c.evaluate(d)[1]['review'])
        self.assertTrue(all(len(r)==3 and max(r)<100 for r in d['book'].values()))
        with TemporaryDirectory() as tmp:
            fp=c.save(tmp,d)
            saved=fp.read_text(encoding='utf8')
            self.assertEqual(json.loads(saved),d)
            for private in ['example','hidden','item_id','50000','other','https']:self.assertNotIn(private,saved)

    def test_stop(self):
        ev=Event()
        ev.set()
        with patch.object(c.w,'discover') as spy:
            with self.assertRaises(c.wx.Problem):c.capture('djinn','example','',0.,lambda _:None,ev)
            spy.assert_not_called()

    def test_intersection(self):
        p=e.profile('djinn')
        a=[dict(id=1,by='a',price=10000,filters=None,filled=0,amount=1,name=next(iter(p['outputs'])))]
        b=[dict(a[0],price=9000)]
        self.assertEqual(c.w.depth(p,a,b,set())[0][a[0]['name']],[9.])
        with self.assertRaises(c.wx.Problem):c.w.depth(p,a+a,b,set())
        self.assertFalse(c.w.depth(p,a,b,{1})[0][a[0]['name']])
        self.assertFalse(c.w.depth(p,a,[],set())[0][a[0]['name']])

    def test_grouped(self):
        clock=Clock()
        names=list(dict.fromkeys(n for k in c.NEW for n in e.profile(k)['outputs']))
        self.assertEqual(len(names),16)
        def call(key,params,*_):
            self.assertLessEqual(len(params['name']),12)
            return [] if params.get('own') else [dict(name=n,game='csgo',by=str(i),price=75000-j,
                 amount=1,filled=0,filters=None,id=1000+10*names.index(n)+j)
                 for n in params['name'] for j,i in enumerate(['a','b','c'])]
        with patch.object(c.wx,'request_once',call),patch.object(c,'time',clock), \
             patch.object(c.obs,'time',clock),patch.object(c.wx,'time',clock):
            d=c.exits('local',lambda _:None,clock)
        self.assertEqual(d['wx_calls'],6)
        self.assertAlmostEqual(c.exit_metrics(d)['djinn']['cap'],74.999*e.SELL-1)
        self.assertIn('无采购',ui.depth_view(d))
        stem=next(iter(e.profile('djinn')['outputs']))
        d['book'][stem]=d['known'][stem]=[]
        self.assertIsNone(c.exit_metrics(d)['djinn']['cap'])
        self.assertTrue(c.exit_metrics(d)['fowl']['passed'])
