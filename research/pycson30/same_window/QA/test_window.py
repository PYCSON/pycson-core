"""Generated observations only. No network or market database."""
import json,subprocess,unittest,itertools,random,contextlib,io
from copy import deepcopy
from fractions import Fraction as F
from unittest.mock import patch
from pathlib import Path
from functools import lru_cache
import test_follow as f,test_one as old,test_ten as ten_test
from test_one import T
import paired,ten,follow,windowproof as w

@lru_cache(maxsize=1)
def sample():
    return json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('paired_source.js'))]))

def simulate(loss=None,arrivals=2,price=2800):
    a,b,c,d=deepcopy(sample())
    case=f.Series()
    full=old.materials()
    def add(rows):
        del rows[10+arrivals:]
        for r in rows[10:]:r['mills']=price
    def fail(q):
        # remove only the matching fee on the fifth account; wide depth stays five
        q['record']['pages'][0]['paired'][-1]['fee']='unknown'
    try:
        with patch.object(old,'materials',return_value=full[:10]):case.setUp()
        for i in range(10,10+arrivals):
            case.event(3000,format(i,'032x'),'new',price,2,full[i]['wear'])
        if loss=='B1':fail(a)
        if loss=='weak':
            # Retain 5 qualified buyers per product but remove the stage margin.
            for p in c['record']['pages'][2:]:
                for i,r in enumerate(p['diagnostic']['rows']):
                    r['fen']=15000-100*i
                    p['lines'][i][2]=r['fen']
        if case.p.first(a)['again']:
            case.ready()
            if loss=='B2':fail(b)
            with patch.object(ten,'decide',side_effect=AssertionError('repick')):
                r=case.p.finish(b)
                for i,q in enumerate((c,d),1):
                    if not r['more']:break
                    if loss=='CD'[i-1]:fail(q)
                    assert case.advance(i,add)['more']
                    r=case.observe(i,q)
        return json.loads(case.p.output.read_text(encoding='utf8'))
    finally:case.doCleanups()

def gap(rnd):
    return w.coverage(rnd,paired.conflicts(rnd),paired.eligible,paired.by_order)
def decode():
    return paired.decode(deepcopy(sample()[0]),f.cue.Pin(3,1,T,b''),T+5000)
def concise(d):
    a=d['follow'];b=d['first_decision'];plan=b['pressure_example']
    return dict(basis=b.get('basis','legacy_visible'),mix=[plan['gallery'],plan['cs20']],
       support=plan['support_plan'],cost_mills=plan['face_mills'],
       first_selection_stress_234=plan['pressure_stress_234_usd'],
       aligned_base_234=[r['current_aligned']['pressure']['pressure_234_usd'] for r in a['audit']['reads']],
       aligned_stress_234=[r['current_aligned']['pressure']['pressure_stress_234_usd'] for r in a['audit']['reads']],
       stage_across_reads=all(r['current_aligned']['pressure']['pressure_stage'] for r in a['audit']['reads']),
       stress_across_reads=a['audit']['aligned_stress_line_all'],substitutions=[s['postcheck']['substitutions'] for s in a['steps']],
       confirmed=d['confirmed_furnaces'],real_ev=d['ev_usd'])
if __name__=='__main__':
    with contextlib.redirect_stdout(io.StringIO()):d=simulate()
    print(json.dumps(concise(d),indent=2))

class StrictWindow(unittest.TestCase):
    def test_select_then_lock(self):
        d=simulate();s=concise(d)
        self.assertEqual(s['mix'],[4,6])
        self.assertEqual(s['support'],'8+2')
        self.assertEqual(s['cost_mills'],29600)
        self.assertEqual(s['first_selection_stress_234'],s['aligned_stress_234'][0])
        self.assertTrue(d['follow']['field_chain_stress'])
        self.assertTrue(d['follow']['field_chain_stage'])
        self.assertEqual(s['substitutions'],[0,0])
        self.assertEqual(d['follow']['primary_samples'],1)
        self.assertFalse(d['execution_verified'] or d['follow']['CD_verified'])
        self.assertIsNone(d['ev_usd'])
        self.assertNotIn('fake_',json.dumps(d))
    def test_withdraw_evidence_each_step(self):
        for i,when in enumerate(('B2','C','D')):
            d=simulate(when);z=d['follow']
            self.assertEqual(z['stop_reason'],when[0]+'_aligned_depth')
            self.assertEqual(z['exit_rechecks'],i)
            self.assertTrue(z['audit']['every_read_has_five'])
            self.assertFalse(z['audit']['five_aligned_each_read'])
            last=z['audit']['reads'][-1]['current_aligned']
            self.assertEqual(last['missing_product_slots'],1)
            self.assertEqual(last['diagnostic_minimal_omissions'],[['fee']])
            self.assertFalse(z['field_chain_stage'] or z['field_chain_stress'])
    def test_broad_never_upgrades(self):
        d=simulate('B1');z=d['follow']
        g=d['exit_observation']['first']['first_coverage']
        self.assertEqual(g['diagnostic_minimal_omissions'],[['fee']])
        self.assertEqual(g['minimum_missing_product_slots'],1)
        self.assertEqual(z['basis'],'visible_diagnostic_only')
        self.assertFalse(z['field_chain_stage'] or z['field_chain_stress'])
    def test_weak_qualified_C(self):
        z=simulate('weak')['follow']
        self.assertTrue(z['audit']['five_aligned_each_read'])
        self.assertFalse(z['field_chain_stage'])
        self.assertEqual(z['stop_reason'],'C_aligned_stage')
    def test_zero_or_one_new(self):
        self.assertEqual(simulate(arrivals=0)['stop_reason'],'no_ten')
        d=simulate(arrivals=1)
        self.assertEqual(d['first_decision']['pressure_example']['support_plan'],'9+1')
    def test_same_user_cannot_lend_fields(self):
        a=decode();p=a['pages'][0]
        p['paired'][-1]['pay']=False
        # Lower order has fee but no payment, higher order the opposite.
        self.assertEqual(gap(a)['minimum_missing_product_slots'],1)
        self.assertEqual(sorted(gap(a)['diagnostic_minimal_omissions']),[['fee'],['payment']])
        for m in p['paired']:m['cool']=False
        self.assertEqual(sorted(gap(a)['diagnostic_minimal_omissions']),[['cooldown','fee'],['payment','cooldown']])
    def test_disjoint_wear_bands(self):
        a=decode()
        for r,m in paired.by_order(a['pages'][0]):r['cond']=['wear',[.15,.25]]
        for r,m in paired.by_order(a['pages'][1]):r['cond']=['wear',[.24,.37]]
        self.assertFalse(gap(a)['visible_common_five'])
        self.assertIsNone(gap(a)['diagnostic_minimal_omissions'])
        self.assertEqual(gap(a)['minimum_missing_product_slots'],5)
    def test_ambiguous_and_anonymous_excluded_even_in_diagnostics(self):
        a=decode()
        for r,m in paired.by_order(a['pages'][3]):r['user']=None
        self.assertIsNone(gap(a)['diagnostic_minimal_omissions'])
        a=decode()
        for r,m in paired.by_order(a['pages'][0]):m['shown']=None
        self.assertIsNone(gap(a)['diagnostic_minimal_omissions'])
    def test_masks_oracle(self):
        rng=random.Random(4187)
        for _ in range(32):
            rows=[(rng.randrange(4),rng.randrange(4,8),rng.randrange(64),1<<rng.randrange(9)) for i in range(21)]
            x=rng.randrange(8)
            expected=[len({b for l,h,m,b in rows if l<=x<h and (m&k)==m}) for k in range(64)]
            self.assertEqual(w.depths(rows,x),expected)
    def test_exact_supplements_oracle(self):
        rng=random.Random(2791);hits=0
        for j in range(40):
            pool=[ten_test.row(i,i%2,rng.randrange(50,5000),F(rng.randrange(28,56),100),
                    rng.randrange(5)>0,i if i!=12 or j%2 else 0) for i in range(13)]
            expected={};lo=F(rng.randrange(31,42),100);hi=lo+F('.08')
            for d in itertools.combinations(pool,10):
                if len({r.bucket for r in d})!=10 or sum(r.stable for r in d) not in (8,9):continue
                if lo<=sum(r.wear for r in d)/10<hi:
                    g=sum(r.family==0 for r in d)
                    expected[g]=min(expected.get(g,float('inf')),sum(r.cost for r in d))
            fnd=ten.Finder(pool)
            for g in range(1,10):
                got=fnd.minimum(g,lo,hi,float('inf'),require_new=True)
                self.assertEqual(sum(r.cost for r in got) if got else None,expected.get(g))
                hits+=bool(got)
        self.assertGreater(hits,20)
        print('PASS 360 exact-supplement cases against enumeration, feasible',hits)
    def test_new_bound(self):
        pool=[ten_test.row(i,i%2,3000,F('.34')) for i in range(800)]
        pool.append(ten_test.row(800,1,3001,F('.34'),False))
        fnd=ten.Finder(pool)
        got=fnd.minimum(5,F('.31'),F('.48'),float('inf'),require_new=True)
        self.assertEqual(sum(r.cost for r in got),30001)
        self.assertLess(fnd.visits,900)
        print('PASS 801 synthetic inputs, one slightly dearer new quote, visits',fnd.visits)
