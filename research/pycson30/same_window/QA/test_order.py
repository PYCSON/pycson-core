"""All synthetic. No real credentials, market reads or historic orders."""
import io,contextlib,json,subprocess,unittest
from pathlib import Path
from functools import lru_cache
from unittest.mock import patch
from copy import deepcopy
import test_window as h,test_pair as pair
import paired
from fractions import Fraction

@lru_cache(None)
def source(mode):
    return json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('order_source.js')),mode]))

@lru_cache(None)
def sim(mode):
    with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=source(mode)):
        return h.simulate()

MODES=('exact','baseline','price','legacy','swapped','partial','duplicate','wrongPrice','conflict',
       'stale','zero','frozen','moves','unfilled','total')
def cbook(mode):
    return sim(mode)['follow']['audit']['reads'][2]['current_aligned']
def screen(mode):
    return sim(mode)['follow']['steps'][0]['exit_audit'].get('order_screen')
def summary(mode):
    d=sim(mode)
    f=d['follow']
    x=cbook(mode)
    r=x['identity']['both']
    return dict(same_B_as_exact=d['first_decision']==sim('exact')['first_decision'],
                stop=f['stop_reason'],primary_samples=f['primary_samples'],
                C_p3_display=(screen(mode) or {}).get('pages',[None]*4)[2],
                C_p3_response_counters=source(mode)[2]['rendered'][2],
                C_both_model_depth=r['depth'],C_p3_234_fen=r['after_removal_234_fen'][2],
                C_stress_234_usd=(r['pressure'] or {}).get('pressure_stress_234_usd'),
                C_keyed_only=x.get('order_bound_both'),session=f.get('order_evidence'),
                confirmed_furnaces=d['confirmed_furnaces'],real_ev=d['ev_usd'])

def zero_fields():
    # Different synthetic account strings, null expiry, no counter movement.
    # Test a logical ambiguity, not a replay of an old market event.
    r=pair.decode(source('zeroFields')[0])
    x=paired.current_fields(r,paired.conflicts(r),Fraction(2,5),4,29600,paired.identity.Links([r]))[0]
    return dict(screen=r['audit']['order_screen'],strict=x['order_bound_both'])

class Order(unittest.TestCase):
    def test_total_is_observationally_equivalent_at_zero(self):
        z=zero_fields()
        r=z['screen']
        self.assertEqual(r['matched_rows'],22)
        self.assertEqual(r['total_vs_unfilled_distinguishable'],0)
        self.assertEqual(r['three_distinct_feasible_predictions'],0)
        self.assertTrue({'num','num_minus_both'}<=set(r['consistent_display_rules']))
        self.assertEqual(z['strict']['depth'],[0]*4)
        self.assertIsNone(z['strict']['pressure'])
        self.assertEqual(screen('frozen')['three_distinct_feasible_predictions'],1)
        self.assertEqual(summary('frozen')['session']['distinct_orders_with_three_feasible_predictions'],1)
        self.assertEqual(summary('exact')['session']['distinct_orders_with_three_feasible_predictions'],0)
        self.assertEqual(screen('unfilled')['total_vs_unfilled_distinguishable'],22)

    def test_locked_changes_sign(self):
        a=summary('exact')
        self.assertEqual(a['C_p3_234_fen'],[29800,29700,29600])
        self.assertEqual(a['C_stress_234_usd'],[6.290932,6.146683,6.002727])
        self.assertEqual(a['C_both_model_depth'],[5,5,6,5]) # seven orders, six buyers
        self.assertTrue(a['session']['order_bound_pressure_stress'])
        for m in ('price','baseline','swapped'):
            b=summary(m)
            self.assertEqual(a['C_p3_response_counters'],b['C_p3_response_counters'])
            self.assertTrue(b['same_B_as_exact'])
            self.assertEqual(b['C_both_model_depth'],[5]*4)
            self.assertEqual(b['C_stress_234_usd'],[6.290932,6.146683,-1.994288])
            self.assertEqual(b['C_p3_234_fen'],[29800,29700,11000])
    def test_cannot_use_price_or_order_position(self):
        s=screen('exact')
        self.assertEqual(s['same_price_recovered'],2)
        self.assertEqual(s['real_vs_unfilled_distinguishable'],0)
        self.assertEqual(screen('swapped')['consistent_display_rules'],[])
        self.assertIsNone(summary('swapped')['session']['order_bound_pressure_stress'])
        self.assertIsNone(cbook('price')['order_bound_both']['pressure'])
        self.assertEqual(cbook('price')['order_bound_both']['depth'],[5,5,0,5])
        self.assertIsNone(summary('price')['session']['order_bound_pressure_stress'])
    def test_whole_table_rejected(self):
        for mode,why in [('partial','partial_keys'),('wrongPrice','conflict'),('duplicate','conflict'),
                         ('conflict','conflict'),('stale','time_unbound')]:
            with self.subTest(mode=mode):
                a=summary(mode)
                self.assertTrue(a['same_B_as_exact'])
                self.assertEqual(a['C_p3_display']['kind'],why)
                self.assertEqual(a['C_both_model_depth'],[5,5,0,5])
                self.assertIsNone(a['C_stress_234_usd'])
                self.assertEqual(a['stop'],'C_aligned_depth')
                self.assertIsNone(a['session']['order_bound_pressure_stress'])
    def test_no_recount_no_promotion(self):
        for m in MODES:
            a=summary(m)
            self.assertEqual(a['primary_samples'],1)
            self.assertFalse(a['confirmed_furnaces'])
            self.assertIsNone(a['real_ev'])
            if m=='legacy':
                self.assertIsNone(a['session'])
                continue
            s=a['session']
            self.assertEqual(s['distinct_orders'],22)
            self.assertEqual(s['distinct_orders_separating_total_and_unfilled'],22)
            self.assertFalse(s['remaining_verified'] or s['buyer_confirmed'] or s['execution_verified'])
            self.assertTrue(a['same_B_as_exact'])
    def test_distinguish_real_unfilled_total(self):
        for m,rules in [('moves',['real','real_minus_frozen']),
                        ('unfilled',['num_minus_both','num_minus_real']),
                        ('frozen',['num_minus_both']),('total',[])]:
            s=summary(m)['session']
            self.assertEqual(s['possible_display_rules'],rules)
            self.assertEqual(s['distinct_orders_separating_real_and_unfilled'],1)
        self.assertIsNone(summary('total')['session']['order_bound_pressure_stress'])
        self.assertEqual(summary('exact')['session']['distinct_orders_separating_real_and_unfilled'],0)
        for m in ('frozen','zero'):
            self.assertEqual(summary(m)['C_p3_234_fen'][-1],11000)
    def test_receiver_rechecks_proof(self):
        for how in ('missing','dup','swap','badprice','bool','badcount','counter','extra','downgrade'):
            with self.subTest(how=how):
                b=deepcopy(source('exact')[0])
                p=b['record']['pages'][2];proof=p['screen'];c=proof['cells']
                if how=='missing':c.pop()
                if how=='dup':c[1][0]=c[2][0]
                if how=='swap':c[1][0],c[2][0]=c[2][0],c[1][0]
                if how=='badprice':c[0][1]+=1
                if how=='bool':c[0][2]=True
                if how=='badcount':c[0][2]=2
                if how=='counter':b['rendered'][2]['real']-=1
                if how=='extra':proof['private']='no'
                if how=='downgrade':del p['screen']
                with self.assertRaises(ValueError):pair.decode(b)
    def test_no_page_ids_saved(self):
        report=json.dumps(sim('exact'))
        for x in ('fakeOrder','fake_','mockshop_','"cells"','"orderKeys"'):self.assertNotIn(x,report)
        for page in source('exact')[0]['record']['pages']:
            for r,m in paired.by_order(page):
                for x in (r['oid'],r['user'],m['shop'],m['profile'],m['tag']):self.assertNotIn(x,report)

if __name__=='__main__':
    a=sim('exact')['first_decision']['pressure_example']
    print(json.dumps(dict(synthetic=True,real_windows_added=0,fixture='one hypothetical B, selected C perturbations',
              original_B={k:a[k] for k in ('gallery','cs20','face_mills','support_plan','normalized_mean')},
              zero_counters_single_read=zero_fields(),cases={k:summary(k) for k in MODES}),indent=2))
