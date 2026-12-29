"""Count matching and locked-ten behavior. All inputs generated here, no market."""
import contextlib,io,json,subprocess,unittest,random
from copy import deepcopy
from pathlib import Path
from functools import lru_cache
from unittest.mock import patch
from fractions import Fraction as F
import test_window as h,test_pair as q,test_follow as flow
from test_one import T
import countproof as cp, paired, windowproof, bands, exposure

@lru_cache(None)
def fixture(mode):
    return json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('quantity_source.js')),mode]))

def simulate(mode):
    with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=fixture(mode)):
        return h.simulate()

def compact(mode):
    d=simulate(mode);a=d['follow'];b=d['first_decision'];plan=b['pressure_example']
    last=a['audit']['reads'][-1];row=last['current_aligned']
    audit=a['audit']['reads']
    c=next(v['current_aligned'] for v in audit if v['label']=='C')
    return dict(synthetic=True,basis=b['basis'],support=plan['support_plan'],
        both_count_models_chain_stress=a['both_count_models_chain_stress'],
        C_both_count_models=c['both_count_models'],C_aligned_pressure=c['pressure'],
        C_aligned_ladders=c['after_removal_234_fen'],
        mix=[plan['gallery'],plan['cs20']],face_mills=plan['face_mills'],
        stop=a['stop_reason'],stress_chain=a['field_chain_stress'],latest=last['label'],
        visible_depth=last['depth'],display_only_bounds=row['display_only_bounds'],
        latest_aligned_pressure=row['pressure'],aligned_depth=row['depth'],
        diagnostic_minimal_omissions=row['diagnostic_minimal_omissions'],
        primary=a['primary_samples'],checks=a['exit_rechecks'],
        substitutions=[x['postcheck']['substitutions'] for x in a['steps']],
        count_proof=d['display_changes'],confirmed=d['confirmed_furnaces'],real_ev=d['ev_usd'])

def seq(n=4):
    return [q.decode(q.fixture(t)) for t in (T+500,T+7100,T+13100,T+19100)[:n]]
def target(a,i=0):
    p=a['pages'][0]
    return p['diagnostic']['rows'][i],p['paired'][i]
def set_counts(a,values,i=0):
    r,m=target(a,i)
    n,b,f,v=values
    r.update(num=['integer',n],real=['integer',b],frozen=['integer',f],qty_ok=bool(n and b and b<=n and not f))
    m.update(shown=v)
def check(a):
    return cp.series(a,paired.conflicts(*a))

class Quantity(unittest.TestCase):
    def test_baseline_bcd(self):
        s=compact('stable')
        self.assertEqual(s['stop'],'D_observed')
        self.assertTrue(s['stress_chain'])
        self.assertEqual(s['substitutions'],[0,0])
        self.assertEqual(s['count_proof']['compatible_all_endpoints'],['num_minus_both'])
        self.assertEqual(s['count_proof']['linked_future_only']['compatible_all_endpoints'],['num_minus_both'])
        self.assertEqual(s['count_proof']['real_only_directions'],{'opposite':1})
        self.assertEqual(s['count_proof']['distinct_transitions'],2)
        self.assertEqual(s['count_proof']['changed_orders'],1)
        self.assertEqual(s['count_proof']['transitions'][2]['repeat_or_reverse'],1)
        self.assertFalse(s['count_proof']['remaining_verified'])
        self.assertFalse(s['count_proof']['used_in_selection'])
        self.assertEqual(s['primary'],1)
        self.assertEqual(s['confirmed'],0)
        self.assertIsNone(s['real_ev'])
    def test_sixth_price_reverses_fourth_on_original_ten(self):
        a=compact('control');s=compact('sensitive')
        self.assertTrue(a['stress_chain'] and s['stress_chain'])
        self.assertTrue(a['both_count_models_chain_stress'])
        self.assertFalse(s['both_count_models_chain_stress'])
        for k in ('face_mills','mix','C_aligned_pressure','C_aligned_ladders','substitutions'):
            self.assertEqual(a[k],s[k])
        before=a['C_both_count_models'];after=s['C_both_count_models']
        self.assertEqual(before['depth'],[5,5,6,5])
        self.assertEqual(after['depth'],[5,5,5,5])
        self.assertEqual(before['after_removal_234_fen'][2][-1],29600)
        self.assertEqual(after['after_removal_234_fen'][2][-1],10000)
        x,y=[p['pressure']['pressure_stress_234_usd'] for p in (before,after)]
        self.assertEqual(x[:2],y[:2]);self.assertGreater(x[2],0);self.assertLess(y[2],0)
        diff=F(3,10)*(paired.v.payouts(29600)-paired.v.payouts(10000))
        self.assertAlmostEqual(x[2]-y[2],float(diff),delta=.000001)
        self.assertIsNone(s['real_ev'])
        self.assertFalse(after['quantity_verified'])
        self.assertEqual(s['count_proof']['status'],'unresolved')
    def test_thin_sensitivity_no_implicit_zero_price(self):
        a=compact('thin')
        self.assertTrue(a['stress_chain'])
        self.assertFalse(a['both_count_models_chain_stress'])
        self.assertEqual(a['C_both_count_models']['depth'],[5,5,4,5])
        self.assertIsNone(a['C_both_count_models']['pressure'])
    def test_reprice_before_same_buyer_dedup(self):
        x=h.decode()
        for p in x['pages']:
            for r,m in paired.by_order(p):r['num'][1]=2
        p=x['pages'][0]
        r=p['diagnostic']['rows'][4];m=p['paired'][4]
        r['num'][1]=1;m['fee']='nominal'
        fields,_=paired.current_fields(x,set(),F('.34'),4,29600)
        self.assertEqual(fields['both_count_models']['depth'],[5]*4)
        self.assertEqual(fields['after_removal_234_fen'][0], [16400,16300,16200])
        self.assertEqual(fields['both_count_models']['after_removal_234_fen'][0], [16300,16200,16100])
    def test_no_rescue(self):
        a=compact('stable')
        for mode,k,missing in [('quantity',0,[['quantity']]),('expiry',1,[['quantity','expiry']])]:
            s=compact(mode)
            self.assertEqual(s['support'],'8+2')
            self.assertEqual([s[x] for x in ('mix','face_mills')],[a[x] for x in ('mix','face_mills')])
            self.assertEqual(s['visible_depth'],[5]*4)
            self.assertEqual(s['aligned_depth'],[5,5,4,5])
            self.assertEqual(s['stop'],'C_aligned_depth')
            self.assertEqual(s['diagnostic_minimal_omissions'],missing)
            self.assertEqual(s['display_only_bounds']['any_display']['missing'],k)
            self.assertEqual(s['display_only_bounds']['num_minus_both']['missing'],k)
            self.assertIsNone(s['latest_aligned_pressure'])
            self.assertEqual(s['substitutions'],[0])
            self.assertFalse(s['stress_chain'])
    def test_identity_conflict_in_later_read(self):
        s=compact('profile')
        self.assertEqual(s['stop'],'C_aligned_depth')
        self.assertGreater(s['count_proof']['excluded_pair_counts']['identity_conflict'],0)
        self.assertEqual(s['display_only_bounds']['any_display']['missing'],1)
    def test_freeze_absent_cannot_distinguish(self):
        a=seq(2)
        set_counts(a[0],(6,0,0,6));set_counts(a[1],(6,2,0,4))
        d=check(a)
        self.assertEqual(d['compatible_all_endpoints'],['num_minus_both','num_minus_real'])
        self.assertEqual(d['status'],'unresolved')
        self.assertEqual(d['linked_future_only']['status'],'no_match')
        self.assertEqual(d['matched_without_exact_profile_or_expiry'],20)
    def test_fully_static_not_a_sample(self):
        d=check(seq())
        self.assertEqual(d['status'],'no_change')
        self.assertIsNone(d['compatible_deltas'])
        self.assertEqual(d['independent_samples_added'],0)
        self.assertEqual(d['matched_orders'],20)
        self.assertEqual(d['distinct_transitions'],0)
    def test_do_not_stitch_across_missing(self):
        a=seq(3)
        set_counts(a[2],(3,1,0,2))
        target(a[1])[0]['oid']='a'*32
        d=check(a)
        self.assertEqual(d['changed_orders'],0)
        self.assertEqual(d['transitions'][1]['new_order'],1)
    def test_filter_each_conflict(self):
        for changes,reason in [({'tag':'b'*32},'terms_changed'),({'fen':31000},'price_changed'),
              ({'shown':None},'unattributed'),({'active':False},'inactive'),
              ({'profile':None},'identity_unknown'),({'user':None},'identity_unknown'),
              ({'real':['decimal',0]},'type_changed'),({'cool':True},'terms_changed'),
              ({'cond':['unknown',None]},'unknown_conditions'),
              ({'num':['blank',None]},'quantity_problem'),({'expiry':['integer','ms','near']},'expiry_problem')]:
            a=seq(2);r,m=target(a[1]);(r if next(iter(changes)) in r else m).update(changes)
            self.assertEqual(check(a)['excluded_pair_counts'],{reason:1})
    def test_changed_price_order_can_never_continue_same_count(self):
        a=seq(2);p=a[1]['pages'][0]
        p['diagnostic']['rows'].reverse();p['paired'].reverse()
        self.assertEqual(check(a)['matched_orders'],20)
        target(a[1])[0]['fen']+=1
        self.assertEqual(check(a)['matched_orders'],19)
    def test_display_change_with_static_fields(self):
        a=seq(2);set_counts(a[0],(2,0,0,2));set_counts(a[1],(2,0,0,1))
        self.assertEqual(check(a)['status'],'inconsistent')
        self.assertEqual(check(a)['compatible_deltas'],[])
    def test_clock_and_duplicates(self):
        a=seq(2)
        self.assertEqual(check([a[0],deepcopy(a[0])])['status'],'clock_conflict')
        a[1]['stamps'][0][2]+=3000
        self.assertEqual(check(a)['status'],'clock_conflict')
        a=seq(2);target(a[0])[0]['oid']=target(a[0],1)[0]['oid']
        with self.assertRaises(ValueError):check(a)
    def test_live_path_no_ids_in_report(self):
        s=simulate('stable');out=json.dumps(s)
        for raw in fixture('stable'):
            for page in raw['record']['pages']:
                for r,m in paired.by_order(page):
                    for val in (r['user'],r['oid'],m['tag']):self.assertNotIn(val,out)
        self.assertIsNone(s['market_basis']['trade_up_ready_at'])
    def test_brute_force_endpoint_models(self):
        # Oracle uses every candidate rule at both levels, simple enumeration.
        choices=[lambda n,b,f:n,lambda n,b,f:b,lambda n,b,f:n-b,
                 lambda n,b,f:n-f,lambda n,b,f:n-b-f,lambda n,b,f:b-f]
        rng=random.Random(79)
        for _ in range(600):
            base=[]
            for i in range(2):
                n=rng.randrange(1,8);b=rng.randrange(n+1);f=rng.randrange(n+1);q0=rng.randrange(n+1)
                base.append((n,b,f,q0))
            x,y=base
            exp={name for name,fn in zip(cp.RULES,choices) if all(fn(*a[:3])==a[3] for a in base)}
            self.assertEqual(exp,cp.fits(x)&cp.fits(y))
            delta=[j-i for i,j in zip(x,y)]
            self.assertTrue(exp<=cp.fits(delta))
    def test_same_wear_not_union_of_pages(self):
        r=h.decode();m=bands.mapping(exposure.PR)
        lo,hi=bands.bounds(exposure.PR)
        x=float((lo+hi)/2)
        for i,page in enumerate(r['pages'][:2]):
            a,z=m[page['goods']];y=round(float(a)+x*float(z),7)
            for rr,_ in paired.by_order(page):rr['cond']=['wear',[.15,y] if i==0 else [y,.37]]
        v=h.gap(r)['display_only_bounds']
        self.assertGreaterEqual(v['any_display']['missing'],5)
    def test_do_not_sum_orders_or_borrow_partial_fields(self):
        r=h.decode();p=r['pages'][0]
        p['paired'][-1]['pay']=False
        self.assertEqual(h.gap(r)['display_only_bounds']['any_display']['missing'],1)
        p['paired'][-1]['pay']=True
        p['diagnostic']['rows'][-1]['user']=p['diagnostic']['rows'][-2]['user']
        p['paired'][-1]['profile']=p['paired'][-2]['profile']
        self.assertEqual(h.gap(r)['display_only_bounds']['any_display']['missing'],1)

if __name__=='__main__':
    print(json.dumps(dict(real_windows_added=0,observed_payouts=0,synthetic=True,
        cases={mode:compact(mode) for mode in ('control','sensitive','thin','stable','quantity','expiry','profile')}),indent=2))
