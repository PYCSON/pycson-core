"""Isolated market, real parser and ephemeral SQLite. No private data or outbound traffic."""
import contextlib,io,json,random,re,unittest
from copy import deepcopy
from functools import lru_cache
from unittest.mock import patch
from test_buyer import source,h
import test_pair
import orderchange as oc

MODES=('flat','all','only5','bothB','decoy','reordered','fifth','alternate','revert','missedD',
       'timeOnly','quantityOnly','split','price','terms','replace','total','broken','fieldTypes',
       'oldMove','overlap','seconds','back','missing','stringMS','oldClip','null','alias','aliasNull',
       'early','shifted','early_loss','shifted_loss','legacy')

@lru_cache(None)
def run_case(name):
    mode=name.split('_')[0]
    frames=deepcopy(source('delta_'+('all' if name=='legacy' else mode)))
    if name=='legacy':
        for frame in frames:
            for p in frame['record']['pages']:
                for m in p['paired']:del m['ut']
    observe=h.f.Series.observe
    def read(self,i,q):
        if name.endswith('_loss') and i==2:
            r=self.p.locked[-1]
            self.event(125200,r.key,'removed',r.cost,r.n)
        return observe(self,i,q)
    with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=frames),patch.object(h.f.Series,'observe',read):
        return h.simulate(price=2730)

def trace(mode):
    return run_case(mode)['follow']['account_trace']

def cut(mode,i):
    return trace(mode)['cuts'][i]['order_changes']

def end(mode):
    return run_case(mode)['follow']['order_updates']

def c_pages(k):
    return cut(k,1)['pages']

def summary(mode):
    d=run_case(mode);f=d['follow']
    a=d['first_decision']['pressure_example']
    rows=[]
    for step in trace(mode)['cuts']:
        c=step['order_changes']
        counts=oc.Counter()
        for p in c['pages']:counts.update(p['matched_changes'])
        rows.append(dict(through=step['through'],pages_moving=c['pages_with_bounded_change'],
              direct_seats=c['direct_top5_slots'],direct_moving=c['direct_top5_with_change'],
              mapped_moving=c['mapped_top5_with_change'],cross=dict(counts),
              pressure_stress_234_usd=(step['mapped_pressure'] or {}).get('pressure_stress_234_usd')))
    return dict(plan=a['support_plan'],cost_mills=a['face_mills'],mix=[a['gallery'],a['cs20']],
              stop=f['stop_reason'],real_ev=d['ev_usd'],confirmed=d['confirmed_furnaces'],
              elapsed_cd_ms=[q['batch_clock']['from_earliest_ms'] for q in f['steps']],
              substitutions=[q['postcheck']['substitutions'] for q in f['steps']],
              original_ten=[q['postcheck']['reobserved_without_invalidation'] for q in f['steps']],
              observations=rows,overlap=end(mode))

class Changes(unittest.TestCase):
    def test_distinguish_same_twenty_and_unrelated_motion(self):
        for name,n in [('decoy',0),('all',20),('fifth',4),('alternate',0)]:
            for i in [1,2]:
                self.assertEqual(cut(name,i)['pages_with_bounded_change'],4)
                self.assertEqual(cut(name,i)['direct_top5_slots'],20)
            self.assertEqual(end(name)['same_direct_orders_with_movement_in_C_and_D'],n)
            self.assertTrue(trace(name)['conditional_stress_each_read'])
        for i in [1,2]:
            self.assertEqual(cut('alternate',i)['direct_top5_with_change'],4)
        self.assertEqual(cut('alternate',1)['direct_b2_changed_every_followup'],4)
        self.assertEqual(cut('alternate',2)['direct_b2_changed_every_followup'],0)
        self.assertEqual(trace('decoy'),trace('reordered'))
    def test_same_bids_only(self):
        for name,role in [('timeOnly','flat_inside'),('quantityOnly','changed_same_time'),
                         ('split','flat_inside'),('missing','changed_unknown_time'),
                         ('oldMove','changed_before_cut'),('overlap','changed_edge')]:
            self.assertGreater(c_pages(name)[0]['matched_changes'][role],0)
            self.assertEqual(cut(name,1)['pages_with_bounded_change'],0)
        self.assertEqual(c_pages('split')[0]['matched_changes']['changed_same_time'],1)
        for name,why in [('replace','new_or_missing_order'),('total','total_changed'),
                         ('terms','price_or_terms_changed'),('price','price_or_terms_changed')]:
            self.assertEqual(c_pages(name)[0]['pair_counts'][why],5)
            self.assertEqual(cut(name,1)['pages_with_bounded_change'],0)
    def test_anchor_incompatibility(self):
        for m in ['only5','bothB']:
            b=cut(m,0)
            self.assertEqual(b['pages_with_bounded_change'],4)
            self.assertEqual(b['direct_top5_slots'],16)
            self.assertEqual(b['direct_top5_with_change'],0)
            self.assertIsNone(trace(m)['cuts'][0]['mapped_pressure'])
        self.assertEqual(cut('decoy',0)['direct_top5_slots'],20)
        self.assertEqual(cut('decoy',0)['direct_top5_with_change'],0)
    def test_no_null_or_profile_credit(self):
        for name in ['null','aliasNull','alias']:
            self.assertEqual(cut(name,1)['pages_with_bounded_change'],4)
            self.assertEqual(cut(name,1)['direct_top5_slots'],0)
        self.assertEqual(end('alias')['same_mapped_orders_with_movement_in_C_and_D'],20)
        for name in ['null','aliasNull']:
            self.assertEqual(c_pages(name)[0]['pair_counts']['null_expiry_with_change'],5)
            self.assertEqual(cut(name,1)['mapped_top5_slots'],0)
            self.assertIsNone(trace(name)['conditional_stress_each_read'])
    def test_repeat_and_rollback(self):
        for m in ['back','revert','missedD']:
            self.assertEqual(cut(m,1)['direct_top5_with_change'],20)
            self.assertEqual(cut(m,2)['direct_top5_with_change'],0)
            self.assertEqual(cut(m,2)['pages'][0]['matched_changes']['flat_same_time' if m=='missedD' else 'changed_backward'],6 if m=='missedD' else 5)
        for m in ['all','stringMS','oldClip']:
            self.assertEqual(cut(m,1)['direct_top5_with_change'],20)
        self.assertEqual(cut('flat',2)['pages_with_bounded_change'],0)
    def test_timing_and_material_loss(self):
        self.assertEqual(run_case('early')['first_decision'],run_case('shifted')['first_decision'])
        self.assertEqual(run_case('early')['first_decision'],run_case('shifted_loss')['first_decision'])
        self.assertEqual(summary('early')['elapsed_cd_ms'],[6200,6200])
        self.assertEqual(summary('shifted')['elapsed_cd_ms'],[8200,8200])
        self.assertEqual([r['whole_second_slots'] for r in c_pages('seconds')],[0,0,1,3])
        self.assertEqual(end('early')['same_direct_orders_with_movement_in_C_and_D'],10)
        self.assertEqual(end('shifted')['same_direct_orders_with_movement_in_C_and_D'],20)
        self.assertEqual(summary('early_loss')['stop'],'D_observed')
        self.assertEqual(summary('shifted_loss')['stop'],'D_original_lost')
        self.assertEqual(summary('shifted_loss')['original_ten'],[10,9])
        self.assertEqual(summary('shifted_loss')['substitutions'],[0,0])
        self.assertIsNone(end('shifted_loss')['same_direct_orders_with_movement_in_C_and_D'])
    def test_numeric_inputs_and_legacy(self):
        fields=run_case('fieldTypes')['exit_observation']['first']['update_fields'][0]
        self.assertEqual(fields,dict(missing=1,null=1,blank=1,zero=1,invalid=2))
        self.assertIn('before_creation',run_case('broken')['follow']['steps'][0]['exit_audit']['update_fields'][0])
        self.assertFalse(end('legacy')['completed_reads'])
        self.assertIsNone(end('legacy')['same_direct_orders_with_movement_in_C_and_D'])
        self.assertEqual(run_case('legacy')['first_decision'],run_case('all')['first_decision'])
        for bad in [['ms',True],['s',1],['s',-240001],['ms',1000],['missing',0],None,{},['extra',None]]:
            q=deepcopy(source('delta_all')[0]);q['record']['pages'][0]['paired'][0]['ut']=bad
            with self.assertRaises(ValueError):test_pair.decode(q)
        q=deepcopy(source('delta_all')[0]);del q['record']['pages'][0]['paired'][0]['ut']
        with self.assertRaises(ValueError):test_pair.decode(q)
    def test_ground_truth_offset_enumeration(self):
        # Independently enumerate all integer offsets consistent with each interval.
        rng=random.Random(317327)
        for _ in range(240):
            t=1800000000000
            a=t+rng.randint(200,5000);b=a+rng.randint(1,500)
            d=((a+b)//2)//1000*1000
            lo=max(d-b,-rng.randint(0,600));hi=min(d+999-a,rng.randint(0,600))
            self.assertLessEqual(lo,hi)
            admissible=list(range(lo,hi+1))
            # The previous observation ends before this material pin.
            prev=t-1000
            old=(t-10000,t-10000)
            valid_ticks=0
            for k in range(-1,7):
                u=t+k*1000
                expected=all(u>t+z and u+999<=max(d,a+z) for z in admissible)
                valid_ticks+=expected
                self.assertEqual(oc.bracket(old,(u,u+999),prev,t,[a,b,d],(lo,hi))=='inside',expected)
            self.assertEqual(oc.slots(prev,t,[a,b,d],(lo,hi)),valid_ticks)
            for u in [t+hi,t+hi+1,max(d,a+lo),max(d,a+lo)+1]:
                expected=all(u>t+z and u<=max(d,a+z) for z in admissible)
                self.assertEqual(oc.bracket(old,(u,u),prev,t,[a,b,d],(lo,hi))=='inside',expected)
    def test_no_real_promotion_no_leak(self):
        for mode in MODES:
            d=run_case(mode);out=json.dumps(d)
            self.assertNotIn('"ut"',out)
            self.assertNotIn('_update_seats',out)
            self.assertNotIn('updated_at',out)
            self.assertNotIn('maker_',out)
            self.assertNotIn('synthshop_',out)
            self.assertIsNone(d['ev_usd'])
            self.assertFalse(d['execution_verified'])
            self.assertEqual(d['confirmed_furnaces'],0)
            self.assertEqual(d['follow']['primary_samples'],1)
            self.assertEqual(end(mode)['independent_samples_added'],0)
            for c in trace(mode)['cuts']:
                self.assertFalse(c['order_changes']['used_in_pricing'])
                self.assertFalse(c['order_changes']['expiry_inferred'])
                self.assertIsNone(re.search(r'[0-9a-f]{32}',json.dumps(c['order_changes'])))
                self.assertEqual(c['locked_face_mills'],29460)
if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_samples=0,scenarios={m:summary(m) for m in MODES}),indent=2))
