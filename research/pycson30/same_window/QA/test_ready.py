"""Causality tests. Synthetic readers and a temporary WAL only, with a fake clock."""
import json,sys,io,contextlib,subprocess,unittest,random
from copy import deepcopy
from fractions import Fraction as F
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from unittest.mock import patch
from test_buyer import h
from test_one import T
import ready,follow,ten

def intervals(first,span):
    a,b=divmod(span-245,3)
    assert a>=1045
    return [first,a,a,a+b]

@lru_cache(None)
def observations(mode,first,length,extra):
    plan=[intervals(first,length),intervals(first+length+2400,length+extra),
          intervals(3500,4580),intervals(3500,4580)]
    return json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('supply_source.js')),
                   'delta_life_event_'+mode,'',json.dumps(plan)]))

CASES=('pair','nine','laterDeal','dropAfter','priceRose','lateCorrection','withdrawFirst','withdrawSecond',
       'firstTooSoon','noFill','allStable','collision','unpriced','feedGap','waitLong','oldPanel','searchLimit',
       'paceEdge','slowerFirst','slowerSecond','badTerm','staleBook','cLost','dLost','recovery','lateQuote',
       'cutBackfill','sparse')
@lru_cache(None)
def simulate(k):
    z=h.f.Series()
    with contextlib.redirect_stdout(io.StringIO()):
        try:return scenario(z,k)
        finally:z.doCleanups()

def scenario(z,k,variant=None):
    full=h.old.materials()
    count=9 if k=='nine' else (10 if k=='allStable' else 8)
    base=full[:count]
    when=9000 if k in ('waitLong','oldPanel') else 3000
    def write(m,key,kind='new',p=2730,w=True):
        z.event(m,format(key,'032x'),kind,p,2,full[key]['wear'] if w else None)
    with patch.object(h.old,'materials',return_value=base):
        h.old.Test.setUp(z)
        with patch.object(h.old.engine,'One',ready.Gated):z.p=h.old.Test.activate(z)
        s=z.p
        s.follow=True;s.extended=k!='oldPanel'
        advance=s.sleep
        pending=True
        def tick(duration):
            nonlocal pending
            before=z.t[0]
            advance(duration)
            now=z.t[0]-T
            for t in range(3000,25000,5000):
                if before<T+t<=T+now:
                    z.traffic(T+t,T+t)
                    z.writer.execute("update session set heartbeat_ms=?",(T+t,));z.writer.commit()
            if k=='feedGap' and before<T+1800<=z.t[0]:
                z.writer.execute("insert into health values(1,?,'lost',1)",(T+1800,))
                z.writer.commit()
            if pending and now>=when:
                pending=False
                if k in ('noFill','allStable'):return
                for key in range(count,10):
                    if k=='collision' and key==9:
                        z.event(when,format(key,'032x'),'new',2730,2,full[8]['wear'])
                    elif k=='lateQuote' and key==9:
                        write(when,key,p=3100);write(when+20,key,'update')
                    else:write(when,key,w=k!='unpriced')
        s.sleep=tick
        with patch.object(ready,'possible',return_value=None) if k=='searchLimit' else contextlib.nullcontext():
            gate=s.arm()
    def result():
        d=json.loads(s.output.read_bytes())
        if variant:return d
        assert isinstance(follow.present(d),str)
        assert d['confirmed_furnaces']==0 and d['ev_usd'] is None and not d['execution_verified']
        t=d['gate']['before_pages'];chain=d.get('follow',{})
        choice=d.get('first_decision',{}).get('pressure_example',{})
        assert all(a.get('postcheck',{}).get('substitutions',0)==0 for a in chain.get('steps',[]))
        assert not any(format(v,'032x') in json.dumps(t) for v in range(12))
        activity=chain.get('material_activity',{})
        return dict(stop=chain.get('stop_reason') or d.get('stop_reason') or t['status'],
             plan=choice.get('support_plan'),face_mills=choice.get('face_mills'),clock=t,
             primary_windows=d.get('paired_windows',0),followups=chain.get('exit_rechecks',0),
             signal_seats=[a['ten_event']['seats'] for a in activity.get('cuts',[])],
             stage_fields=chain.get('field_chain_stage'),real_ev=None)
    if gate.get('skip'):return result()
    assert s.origin<=s.release and s.release<=s.deadline-ready.B_MIN
    first=s.release-T+(3400 if k in ('staleBook','sparse','badTerm') else 400)
    if k=='firstTooSoon':first=s.release-T-1
    length=11070 if k in ('paceEdge','slowerSecond','slowerFirst') else 4580
    length+=int(k=='slowerFirst')
    mode={'badTerm':'wear','staleBook':'noSignal','sparse':'born'}.get(k,'future')
    if variant:mode="later_"+variant
    a,b,c,d=deepcopy(observations(mode,first,length,int(k=='slowerSecond')))
    if k=='cutBackfill':write(2000,10,p=100);write(2100,11,p=100)
    if k=='laterDeal':write(4000,10,p=100);write(4200,11,p=100)
    if k=='dropAfter':write(4000,9,'update',p=2000)
    if k=='priceRose':write(4000,9,'update',p=3200);write(4100,9,'update')
    if k=='lateCorrection':write(3020,9,'update',p=2500)
    if k=='withdrawFirst':write(3900,9,'removed');write(4000,10,p=100)
    if k=='recovery':write(4400,9,'removed');write(4500,9,'new')
    z.t[0]=a['record']['stop']+5
    z.traffic(T+3000,z.t[0])
    z.writer.execute('update session set heartbeat_ms=?',(z.t[0],));z.writer.commit()
    if not s.first(a)['again']:return result()
    if k=='withdrawSecond':write(b['record']['stop']-T-50,9,'removed')
    if k in ('cutBackfill','laterDeal'):assert all(int(l.key,16)<10 for l in s.locked)
    z.ready()
    with patch.object(ten,'decide',side_effect=AssertionError('no repick')):
        if not s.finish(b)['more']:return result()
        for n,body in enumerate((c,d),1):
            def update(rows):
                del rows[10:]
                for r in rows[count:]:r['mills']=2730
                if k=='cLost' and n==1 or k=='dLost' and n==2:del rows[1]
            if not z.advance(n,update)['more']:return result()
            if not z.observe(n,body)['more']:break
    return result()

def oracle():
    gen=random.Random(413)
    lo,hi=ready.bands.bounds(ready.exposure.PR)
    passed=0
    for _ in range(140):
        rows=[h.ten_test.row(i,gen.randrange(2),gen.randint(1,9999),F(gen.randint(5,80),100),
            gen.randrange(5)!=0,gen.randrange(7) if i==10 else i) for i in range(gen.randint(9,14))]
        def fits(group):
            return (len({r.bucket for r in group})==10 and len({r.family for r in group})==2
                and sum(r.stable for r in group) in (8,9) and lo*10<=sum(r.wear for r in group)<hi*10)
        yes=any(fits(t) for t in combinations(rows,10))
        assert ready.possible(rows)==yes
        passed+=yes
    return dict(cases=140,feasible=passed)

class TestReady(unittest.TestCase):
    def test_eight_source_before_selection(self):
        """Same eight retained items, zero supplements. Only the UI button changes."""
        import ready_writer
        for name in ('legacy317', 'base327'):
            writer=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/name/'journal316.py'
            with self.subTest(writer=name), contextlib.redirect_stdout(io.StringIO()):
                chain,n,ops=ready_writer.run(writer,'chain8')
                self.assertEqual((n,ops),(0,['/arm']))
                self.assertEqual(chain['gate']['before_pages']['status'],'no_fit_in_time')
                d,n,ops=ready_writer.run(writer,'source8')
                self.assertEqual(chain['gate']['retained'],d['gate']['retained'])
                self.assertEqual(sum(d['gate']['retained']),8)
                self.assertEqual((n,ops),(4,['/arm','/first']))
                self.assertEqual(d['stop_reason'],'material_drop')
                self.assertEqual(d['first_decision']['materials']['distinct_buckets'],8)
                first=d['exit_observation']['first']
                self.assertEqual([p['goods'] for p in first['pages']],d['exit_observation']['goods'])
                self.assertEqual(first['first_coverage']['closest_depth_only']['aligned'],[5]*4)
                self.assertIsNone(d['exit_observation']['second'])
                self.assertEqual(d['paired_windows'],0)
                self.assertNotIn('follow',d)
                self.assertFalse(d['execution_verified'])

    def test_oracle(self):
        self.assertTrue(0<oracle()['feasible']<140)
    def test_actual_arrival(self):
        for k in ('pair','nine','waitLong','lateQuote','laterDeal','dropAfter','cutBackfill'):
            d=simulate(k)
            self.assertEqual(d['stop'],'D_observed',(k,d))
            self.assertEqual(d['plan'],'9+1' if k=='nine' else '8+2')
            self.assertEqual(d['face_mills'],29730 if k=='nine' else 29460)
            self.assertEqual(d['primary_windows'],1)
            self.assertEqual(d['followups'],2)
            self.assertEqual(d['clock']['through_second'],10)
            self.assertGreaterEqual(d['clock']['first_request_after_last_quote_ms'],0)
        self.assertEqual(simulate('lateQuote')['clock']['last_quote_lag_ms'],3020)
    def test_do_not_open(self):
        for k in ('noFill','allStable','collision','unpriced','oldPanel'):
            self.assertEqual(simulate(k)['stop'],'no_fit_in_time',k)
        self.assertEqual(simulate('feedGap')['stop'],'feed_gap')
        self.assertEqual(simulate('searchLimit')['stop'],'wear_search_incomplete')
    def test_original_loss(self):
        for k in ('priceRose','withdrawFirst','recovery','lateCorrection'):
            self.assertEqual(simulate(k)['stop'],'first_lost',k)
        self.assertEqual(simulate('withdrawSecond')['clock']['through_second'],9)
        self.assertEqual(simulate('withdrawSecond')['stop'],'B_time_or_material')
        self.assertEqual(simulate('cLost')['stop'],'C_original_missing')
        self.assertEqual(simulate('dLost')['stop'],'D_original_missing')
    def test_boundary(self):
        self.assertEqual(simulate('firstTooSoon')['stop'],'before_material')
        self.assertEqual(simulate('paceEdge')['clock']['slack_ms'],0)
        self.assertEqual(simulate('paceEdge')['stop'],'D_observed')
        self.assertEqual(simulate('slowerFirst')['stop'],'time_budget')
        self.assertEqual(simulate('slowerFirst')['clock']['pace']['pace_margin_ms'],-2)
        self.assertEqual(simulate('slowerSecond')['stop'],'batch_elapsed')
        self.assertEqual(simulate('slowerSecond')['primary_windows'],0)
    def test_fields(self):
        self.assertEqual(simulate('staleBook')['signal_seats'],[20,0,0])
        self.assertFalse(simulate('sparse')['stage_fields'])
        self.assertFalse(simulate('badTerm')['stage_fields'])
        self.assertEqual(simulate('badTerm')['signal_seats'],[20,16,16])
if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,new_real_samples=0,oracle=oracle(),
          cases={k:simulate(k) for k in CASES}),indent=2,sort_keys=True))
