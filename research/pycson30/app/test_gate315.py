"""No network. Synthetic orders and a brute-force small inventory."""
import itertools
import json
import threading
import unittest
from unittest.mock import patch

import gate315 as g


def fixture():
    rows = [[g.title('AUG | Death by Puppy',2),'W',.216+j/100000,4.] for j in range(6)]
    rows += [[g.title('AUG | Momentum',4),'W',.562+j/100000,4.] for j in range(3)]
    rows += [[g.title('P90 | Shallow Grave',3),'W',.405,4.]]
    return dict(format='check315',code='gate',kind='double',version='3.15.3',extra=0.,
                started='2026-12-27T07:10:00+08:00',pass_seconds=[0,5,30,40],elapsed=50,
                rows=rows,book={n:[65,61,60,56] for n in g.OUT},known={n:[] for n in g.OUT})


class Gate(unittest.TestCase):
    def test_title_count(self):
        self.assertEqual(len(g.OUT),12)
        self.assertEqual(len(g.INPUTS),12)
        for k in g.ROUTES:
            p=g.profile(k)
            self.assertEqual(sum(p['allocation'].values()),10)
            self.assertAlmostEqual(sum(g.e.weight(p,p['allocation']).values()),1.)
            g.e.target.limits(p)

    def test_costs(self):
        a=fixture()
        r=g.run(a)['631']
        self.assertTrue(r['order']['gate4'])
        self.assertFalse(r['buyers']['gate3'])
        self.assertAlmostEqual(r['order']['net'][2],60*g.e.SELL-g.e.expense({'W':40}))
        self.assertFalse(g.run(a,18)['631']['order']['gate3'])
        self.assertIn('631',g.display(a))
        self.assertIsNone(g.run(a)['721']['order']['net'][2])

    def test_reverse_gate(self):
        d=fixture()
        z=g.run(d,1.25)['631']
        b=z['wildfire'][3]['breakeven']
        self.assertAlmostEqual((60-b)*g.e.SELL*.3,z['order']['net'][2])
        d['book'][g.MEDAL]=[]
        self.assertFalse(g.run(d)['631']['wildfire'])

    def test_no_fill(self):
        a=fixture()
        a['rows'][1]=a['rows'][0]
        z=g.run(a)['631']
        self.assertIsNone(z['combo'])
        self.assertIsNotNone(z['order']['cap4'])
        self.assertFalse(z['order']['gate3'])

    def test_depth_fail_closed(self):
        d=fixture()
        d['book'][g.MEDAL].pop()
        r=g.run(d)['631']['order']
        self.assertTrue(r['gate3'])
        self.assertFalse(r['gate4'])
        self.assertIsNone(r['net'][3])
        d['book'][g.MEDAL].pop()
        self.assertIsNone(g.run(d)['631']['order']['cap3'])
        d['known'][g.MEDAL]=[100]
        with self.assertRaises(ValueError):
            g.run(d)

    def test_price_only_false_positive(self):
        d=fixture()
        d['book'][g.MEDAL]=[300]*4
        r=g.run(d)['631']['order']
        self.assertGreater(r['net'][3],0)
        self.assertFalse(r['gate3'])
        d['book'][g.MEDAL]=[13]*4
        self.assertFalse(g.run(d)['631']['order']['gate3'])

    def test_clock_and_type(self):
        for key,value in [('code','pulse'),('extra',float('nan')),('pass_seconds',[0,20,22,40])]:
            a=fixture()
            a[key]=value
            with self.assertRaises((ValueError,RuntimeError,AssertionError)):
                g.run(a)

    def test_exhaustive(self):
        a=fixture()
        for j in range(3):
            for col in (0,6,9):
                n,site,x,_=a['rows'][col]
                a['rows'].append([n,site,x+(.007 if col==0 else .011)*(j-1.5),2.4+j*.4])
        items=g.validate(a)
        p=g.profile('631')
        lo,hi=g.e.target.limits(p)
        groups=list(p['allocation'])
        decks=[itertools.combinations([r for r in items if g.INPUTS[r.skin][0]==k],
                                         p['allocation'][k]) for k in groups]
        raw=[sum(r.price for hand in bundle for r in hand) for bundle in itertools.product(*decks)
             if lo<=sum(r.norm for hand in bundle for r in hand)/(10*g.e.UNIT)<hi]
        self.assertAlmostEqual(g.cheapest(p,items)['bill'],g.e.expense({'W':min(raw)/1000})-.99)
        with self.assertRaises(g.e.Budget):
            g.cheapest(p,items,limit=1)

    def test_legacy_wallet_accounting(self):
        import pulse315 as pulse
        d=fixture()
        src=[]
        for j,(name,(group,a,b)) in enumerate(list(pulse.P['inputs'].items())[:4]):
            src.extend([name,'W' if j!=1 else 'Market',.242*b+i*.001,4.] for i in range(5))
        d.update(code='pulse',market_calls=2,book={n:[80,70,60,55] for n in pulse.P['outputs']},
                 reason='checked',rows=src,first=src,known={n:[] for n in pulse.P['outputs']})
        z=g.prior_report(d)
        self.assertAlmostEqual(z['3322']['order']['net'][2],60*g.e.SELL-g.e.expense({'W':28,'Market':12}))
        self.assertAlmostEqual(z['532']['order']['net'][2],60*g.e.SELL-g.e.expense({'W':20,'Market':20}))
        self.assertIn('3322',g.replay_text(d))
        d.update(kind='prefilter',reason='far',pass_seconds=[0,5],rows=[],known={},market_calls=1)
        self.assertTrue(g.prior_report(d)['screen'])

    def test_capture_without_w_inventory(self):
        def order(i,by,price,**kw):
            return dict(name=g.MEDAL,game='csgo',id=i,by=by,price=price,
                        amount=90,filled=0,filters=kw.get('filters'))
        a=[order(1,'me',80000),order(2,'same',60000),order(3,'same',55000),
           order(4,None,54000),order(5,'filtered',69000,filters={'float':.2}),
           order(6,'old',100000)]
        b=a[:5]
        b[1]=order(2,'same',56000)
        with patch.object(g.w,'discover',return_value={}),patch.object(g.io.Meter,'pause'), \
             patch.object(g.wx,'read',side_effect=[a,b,a[:1]]), \
             patch.object(g.time,'time',side_effect=[1750000000+j for j in (0,2,27,32,34)]), \
             patch.object(g.time,'monotonic',side_effect=[0,0,4,38,39,39]):
            d=g.capture('LOCAL_ONLY',0.,lambda s:None,threading.Event())
        self.assertEqual(d['book'][g.MEDAL],[56.,55.,54.])
        self.assertEqual(d['known'][g.MEDAL],[56.])
        self.assertFalse(d['rows'])
        self.assertNotIn('LOCAL_ONLY',json.dumps(d))
        self.assertNotIn('same',json.dumps(d))
        self.assertEqual(g.run(d)['631']['status'],'unfilled')


if __name__=='__main__':
    unittest.main()
