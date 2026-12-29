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
    return json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('supply_source.js')),mode]))

@lru_cache(None)
def sim(mode):
    with contextlib.redirect_stdout(io.StringIO()),patch.object(h,'sample',return_value=source(mode)):
        return h.simulate(price=2690)

MODES=('exact','old','nullMismatch','mismatch','expiry','wrongBuyer','wrongPrice','wrongGoods',
       'wrongRemain','total','orderChange','cached','lost','duplicate','empty','share','own',
       'fee','wear','frozen','noButtonsAfterB','zeroTemplate','zeroAbsent','unknownTemplate')
def report(mode):
    d=sim(mode)
    f=d['follow']
    a=d['first_decision']
    r=f['audit']['reads']
    return dict(stop=f['stop_reason'],basis=a['basis'],first_same_as_control=a==sim('exact')['first_decision'],
             sample_count=f['primary_samples'],plan=a['pressure_example']['support_plan'],
             cost_mills=a['pressure_example']['face_mills'],
             repeat=d['original_ten_check'].get('button_repeat'),
             supply=f.get('supply_observation'),confirmed=d['confirmed_furnaces'],real_ev=d['ev_usd'],
             merged_depth=[q['current_aligned']['identity']['aligned']['depth'] for q in r],
             stress_234=[(q['current_aligned']['identity']['aligned']['pressure'] or {}).get('pressure_stress_234_usd') for q in r],
             steps=[dict(label=k['label'],substitutions=k['postcheck']['substitutions'],
                     third_product=k['exit_audit']['order_screen']['pages'][2]) for k in f['steps']])
class Supply(unittest.TestCase):
    def test_quantity_difference(self):
        t=report('exact'); o=report('old')
        self.assertEqual(t['repeat']['three_predictions'],[1]*4)
        self.assertEqual(t['repeat']['all_fields'],[5]*4)
        self.assertTrue(t['supply']['pressure_stress_only'])
        self.assertEqual(t['merged_depth'],[[5]*4]*4)
        self.assertEqual(o['merged_depth'],[[0]*4]*4)
        self.assertEqual(t['stress_234'],[[6.032147,5.888191,5.743942]]*4)
        self.assertEqual((t['plan'],t['cost_mills']),('8+2',29380))
        self.assertEqual(t['stop'],'D_observed')
        self.assertFalse(sim('exact')['follow']['both_count_models_chain_stress'])
        self.assertEqual(t['steps'][0]['third_product']['supply']['zero_real_positive_display'],4)
    def test_no_buyer_promotion(self):
        a=report('nullMismatch')
        self.assertEqual(a['repeat']['bound_groups'],[5]*4)
        self.assertEqual(a['repeat']['all_fields'],[0]*4)
        self.assertEqual(a['repeat']['null_expiry'],[5]*4)
        self.assertEqual(a['repeat']['profile_mismatch'],[5]*4)
        self.assertIsNone(a['supply']['pressure_stress_only'])
        self.assertEqual(a['stress_234'],[None]*4)
    def test_lock_and_exclusions(self):
        for m in MODES:
            with self.subTest(m=m):
                a=report(m)
                self.assertFalse(a['confirmed'])
                self.assertIsNone(a['real_ev'])
                self.assertEqual(a['sample_count'],1)
                self.assertTrue(all(not x['substitutions'] for x in a['steps']))
                if m in ('old','exact','nullMismatch','zeroTemplate','zeroAbsent','unknownTemplate'):continue
                self.assertTrue(a['first_same_as_control'])
                self.assertIsNone(a['supply']['pressure_stress_only'])
                self.assertLess(a['merged_depth'][-1][2],5)
                self.assertIsNone(a['stress_234'][-1])
                self.assertEqual(len(a['steps']),0 if m=='noButtonsAfterB' else 1)
    def test_no_silent_fallback(self):
        for m in ('lost','wrongBuyer','wrongPrice','wrongGoods','wrongRemain','total','cached','orderChange'):
            self.assertEqual(report(m)['merged_depth'][-1],[5,5,0,5])
        self.assertEqual(report('total')['steps'][0]['third_product']['kind'],'remain_conflict')
        self.assertEqual(report('wrongBuyer')['steps'][0]['third_product']['kind'],'buyer_conflict')
        self.assertEqual(report('noButtonsAfterB')['stop'],'B_aligned_depth')
    def test_group_and_condition_filters(self):
        for m in ('share','mismatch','expiry','duplicate','fee','wear','frozen'):
            self.assertEqual(report(m)['merged_depth'][-1],[5,5,4,5])
        self.assertEqual(report('own')['steps'][0]['third_product']['supply']['excluded_cancel'],1)
        self.assertEqual(report('share')['stop'],'C_identity_depth')
    def test_template_ambiguity(self):
        for m in ('zeroAbsent','unknownTemplate'):
            x=report(m)
            self.assertEqual(x['merged_depth'],[[0]*4]*4)
            self.assertIsNone(x['supply']['pressure_stress_only'])
        x=report('zeroTemplate')
        self.assertEqual(x['merged_depth'],[[5]*4]*4)
        self.assertEqual(x['repeat']['three_predictions'],[0]*4)
        self.assertFalse(x['supply']['remaining_verified'])
        self.assertEqual(x['steps'][0]['third_product']['supply']['template'],'matches_archive')
        for m in ('own','empty'):
            self.assertFalse(report(m)['steps'][0]['third_product']['supply']['display_model_supported'])
            self.assertEqual(report(m)['merged_depth'][-1],[5,5,0,5])
    def test_receiver(self):
        for mode in ('repeat','buyer','tamper','extra','inject'):
            d=deepcopy(source('exact')[0]);p=d['record']['pages'][0]
            x=p['screen']['actions']
            if mode=='repeat':x[0][0]=x[1][0]
            elif mode=='buyer':x[0][1]=x[1][1]
            elif mode=='tamper':x[0][1]='raw-buyer'
            elif mode=='extra':x[0].append(1)
            else:p['paired'][0]['supply_match']=True
            with self.assertRaises(ValueError):pair.decode(d)
    def test_no_identifier_leak(self):
        v=json.dumps(sim('exact')); w=json.dumps(source('exact'))
        for z in ('maker_','#trade_','synthshop_','data-buyerid'):
            self.assertNotIn(z,v+w)
        for p in source('exact')[0]['record']['pages']:
            for oid,account in p['screen']['actions']:
                self.assertNotIn(oid,v);self.assertNotIn(account,v)
if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_windows_added=0,variants={m:report(m) for m in MODES}),indent=2))
