"""Offline generated observations through the production parser and test SQLite."""
import io,contextlib,json,unittest,random
from functools import lru_cache
from copy import deepcopy
from unittest.mock import patch
from test_buyer import source,h
from test_one import T
import follow,birthwindow as bw

CASES=('born','nine','earlyRead','between','last','reprice','msEdge','msPass','firstAfter',
       'secondEdge','change','clockOnly','quantityOnly','noSignal','gap','oldC','reuseID',
       'contradiction','wrongClock','stale','alias','changedID','wrongBuyer','sameShop','badFee',
       'wear','frozen','missing','decoy','mixed','future','backup','lowD','lost','legacy')

def generate(k):
    return deepcopy(source('delta_life_event_'+k))

def simulate(k,frames):
    a,b,c,d=deepcopy(frames)
    if k=='legacy':
        for f in (c,):
            for p in f['record']['pages']:
                for m in p['paired']:
                    del m['tm'];del m['ut']
    z=h.f.Series()
    full=h.old.materials()
    count=11 if k=='nine' else 12
    def update(rows):
        del rows[count:]
        for r in rows[10:]:r['mills']=2730
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            with patch.object(h.old,'materials',return_value=full[:10]):z.setUp()
            z.t[0]=a['record']['stop']+100
            for i in range(10,count):
                key=format(i,'032x')
                z.event(3000,key,'new',2770 if k=='reprice' else 2730,2,full[i]['wear'])
                if k=='reprice':z.event(4500,key,'update',2730,2,full[i]['wear'])
            assert z.p.first(a)['again']
            z.ready()
            with patch.object(h.ten,'decide',side_effect=AssertionError('no repick')):
                response=z.p.finish(b)
                for n,q in enumerate((c,d),1):
                    if not response['more']:break
                    assert z.advance(n,update)['more']
                    if k=='lost' and n==2:
                        row=z.p.locked[-1]
                        z.event(121200,row.key,'removed',row.cost,row.n)
                    response=z.observe(n,q)
            return json.loads(z.p.output.read_bytes())
    finally:z.doCleanups()

@lru_cache(None)
def case(k):return simulate(k,generate(k))
def activity(k):return case(k)['follow']['material_activity']
def cuts(k):return activity(k)['cuts']
def seats(k,lane='ten_event'):return [c[lane]['seats'] for c in cuts(k)]
def report(k):
    d=case(k)
    a=activity(k)
    return dict(basis=d['first_decision']['basis'],plan=d['first_decision']['pressure_example']['support_plan'],
        stop=d['follow']['stop_reason'],confirmed=d['confirmed_furnaces'],real_ev=d['ev_usd'],
        replacements=[q['postcheck']['substitutions'] for q in d['follow']['steps']],
        result=a)

def oracle():
    """Brute-force all small clock offsets and generation instants, independent of the formula."""
    rng=random.Random(703)
    checks=0
    for i in range(140):
        d=10000
        a=d+rng.randint(-90,1000);b=a+rng.randint(1,10)
        compatible=[r for r in range(-10,11) if any(d<=x+r<=d+999 for x in range(a,b+1))]
        if not compatible:continue
        lo=rng.choice(compatible);hi=rng.choice([r for r in compatible if r>=lo])
        cut=d+rng.randint(-2200,1100)
        fit=[(cut+r,x+r) for r in range(lo,hi+1)
             for x in range(a,b+1) if d<=x+r<=d+999]
        actual=bw.limits(cut,[a,b,d],(lo,hi))
        assert actual==(max(x for x,y in fit)+1,min(y for x,y in fit))
        # Count every integer start in a range covering all candidates.
        sec=ms=0
        for t in range(d-2250,d+1001):
            if all(x<t<=y for x,y in fit):ms+=1
            if t%1000==0 and all(x<t and t+999<=y for x,y in fit):sec+=1
        assert bw.opportunities(actual)==dict(ms=ms,whole_seconds=sec)
        checks+=1
    return checks

class Activity(unittest.TestCase):
    def test_clock_extremes(self):
        self.assertGreater(oracle(),100)
        self.assertIsNone(bw.limits(5,[5,6,5],(1,0)))
        self.assertEqual(seats('msEdge'),[0]*3)
        self.assertEqual(seats('msPass'),[20]*3)
        self.assertEqual(seats('firstAfter'),[15]*3)
        self.assertEqual(seats('secondEdge'),[20,15,15])
        self.assertEqual(seats('earlyRead'),[0]*3)
        self.assertEqual([q['window']['whole_seconds'] for q in cuts('earlyRead')[0]['pages']],[0]*4)

    def test_no_backdating(self):
        for k,lag,seat in [('between',3000,0),('last',3000,15),('reprice',4500,0),
                           ('born',3000,20),('nine',3000,20)]:
            self.assertEqual(activity(k)['b_last_quote_lag_ms'],lag)
            self.assertEqual(seats(k,'snapshot_birth')[0],20)
            self.assertEqual(seats(k),[seat]*3)
        self.assertEqual(report('nine')['plan'],'9+1')
        self.assertEqual(report('born')['plan'],'8+2')
        self.assertIn('少 20 席',follow.present(case('between')))
        self.assertEqual(cuts('last')[0]['pages'][0]['eligible_rows']['lost_to_late_quote'],5)

    def test_real_new_order_event_only(self):
        for k in ('born','nine','mixed','future','change'):
            self.assertTrue(activity(k)['conditional_stress_all'])
        self.assertEqual(seats('change','ten_birth'),[20,0,0])
        self.assertEqual(seats('change'),[20,20,20])
        for k in ('noSignal','clockOnly','quantityOnly','oldC','decoy','wrongClock'):
            self.assertEqual(seats(k),[20,0,0],k)
        self.assertEqual(seats('reuseID'),[20,20,0])
        self.assertEqual(seats('gap'),[20,19,19])
        self.assertEqual(seats('contradiction'),[0]*3)
        self.assertEqual(seats('stale'),[0]*3)
        self.assertEqual(cuts('mixed')[1]['pages'][0]['eligible_rows'],dict(explicit=4,born=1))

    def test_bad_identity_terms_and_quantity(self):
        self.assertEqual(seats('alias'),[0]*3)
        for k in ('changedID','sameShop'):
            self.assertEqual(seats(k),[16]*3)
        for k in ('wear','wrongBuyer','frozen','missing'):
            self.assertEqual(seats(k),[20,16,16],k)
        self.assertEqual(seats('badFee'),[20,20,16])

    def test_no_optimistic_repricing(self):
        for k in ('backup','lowD'):
            self.assertEqual(seats(k),[20]*3)
            self.assertFalse(activity(k)['conditional_stress_all'])
        self.assertEqual(cuts('backup')[1]['ten_event']['conditional']['pressure_stress_234_usd'][2],-2.826548)
        self.assertEqual(cuts('lowD')[2]['ten_event']['conditional']['pressure_stress_234_usd'][2],-.190282)
        self.assertEqual(case('lowD')['first_decision'],case('born')['first_decision'])
        self.assertEqual(cuts('lowD')[:2],cuts('born')[:2])
        self.assertIsNone(activity('gap')['conditional_stress_all'])

    def test_missing_is_not_zero(self):
        self.assertFalse(activity('lost')['complete'])
        self.assertEqual(len(cuts('lost')),2)
        self.assertEqual(report('lost')['stop'],'D_original_lost')
        self.assertFalse(activity('legacy')['measured'])
        self.assertNotIn('cuts',activity('legacy'))
        self.assertIsNone(activity('legacy')['conditional_stress_all'])

    def test_no_identity_or_promotion(self):
        for k in CASES:
            x=activity(k)
            self.assertFalse(any(x[a] for a in ('verified_expiries','verified_buyers','confirmed_furnaces',
                'added_samples','used_for_selection','execution_verified','priced_as_live')))
            self.assertNotRegex(json.dumps(x),r'[0-9a-f]{32}|maker_|#trade_|synthshop_|1800000\d{6}')
            d=report(k)
            self.assertIsNone(d['real_ev'])
            self.assertEqual(d['confirmed'],0)
            self.assertFalse(any(d['replacements']))
            for a in x.get('cuts',[]):
                self.assertLessEqual(a['ten_birth']['seats'],a['snapshot_birth']['seats'])
                self.assertLessEqual(a['ten_birth']['seats'],a['ten_event']['seats'])
                for key in ('ten_birth','ten_event','snapshot_birth'):
                    self.assertEqual(a[key]['seats']==20,bool(a[key]['conditional']))

if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_windows=0,exhaustive_clocks=oracle(),
        scenarios={k:report(k) for k in CASES}),indent=2,sort_keys=True))
