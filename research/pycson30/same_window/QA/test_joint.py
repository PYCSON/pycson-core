"""Synthetic single-unit regression through the exact panel parser and WAL reader."""
import json,unittest,contextlib,io,random
from functools import lru_cache
from copy import deepcopy
import test_ready as base
import test_pair as pair
import jointdeadline as joint

@lru_cache(None)
def run(k):
    z=base.h.f.Series()
    with contextlib.redirect_stdout(io.StringIO()):
        try:return base.scenario(z,'nine' if k=='cn' else 'sparse','joint_'+k)
        finally:z.doCleanups()

MODES='threshold thresholdPlus inside startOld lostDepth renew endOnly confirmed conflict none payment generic delivery cn offset exact firstOnly secondOnly tie badDate noZone different short injected duplicate span hidden replacement sameGroup hiddenFee'.split()

def cut(k,i=1):return run(k)['follow']['joint_deadline']['cuts'][i]
def slim(k):
    d=run(k);f=d['follow']
    return dict(first=d['first_decision']['pressure_example']['support_plan'],
            stop=f['stop_reason'],field_stress=f['field_chain_stress'],
            guard_C=f['steps'][0]['exit_audit']['joint_deadline']['pages'][2],
            joint=f['joint_deadline'])

def clock_oracle():
    g=random.Random(147)
    for _ in range(500):
        b=1000;stop=b+g.randint(0,29000)
        high=g.randint(-1500,2100);low=high-g.randint(0,1000)
        delta=30000+stop-b+max(0,high)+g.choice([-1,0,1,3])
        expected=delta+b>stop+30000 and all(delta+b>stop+30000+off for off in range(low,high+1))
        assert expected==(delta>joint.required(b,stop,high))
    return 500

class Deadline(unittest.TestCase):
    def test_end_of_sweep(self):
        self.assertEqual(clock_oracle(),500)
        self.assertEqual(cut('threshold')['api_depth'][2],5)
        self.assertEqual(cut('thresholdPlus')['api_depth'][2],6)
        self.assertEqual(cut('endOnly')['api_depth'][2],5)
        self.assertEqual(cut('startOld')['api_depth'][2],5)
        self.assertEqual(cut('renew')['api_depth'][2],6)
        self.assertEqual(slim('inside')['guard_C']['minimum_exclusive_ms'],31644)
        self.assertEqual(slim('inside')['guard_C']['wait_ms'],1590)
        self.assertEqual(slim('lostDepth')['stop'],'C_aligned_depth')
        self.assertIsNone(cut('lostDepth')['api_pressure'])
    def test_price_break(self):
        q=cut('inside')['api_pressure']
        self.assertEqual(q['pressure_234_usd'][2],0.148575)
        self.assertEqual(q['pressure_stress_234_usd'][2],-0.161608)
        self.assertTrue(q['pressure_line'])
        self.assertFalse(q['pressure_line_stress'])
        self.assertFalse(slim('inside')['field_stress'])
        self.assertTrue(slim('thresholdPlus')['field_stress'])
    def test_visible_only(self):
        self.assertEqual(slim('cn')['first'],'9+1')
        for mode in ('exact','cn','offset'):
            for q in slim(mode)['joint']['cuts']:
                self.assertEqual(q['additional_seats'],20)
                self.assertEqual(q['api_depth'],[0]*4)
                self.assertEqual(q['conditional_depth'],[6]*4)
                self.assertIsNone(q['api_pressure'])
                self.assertIsNotNone(q['conditional_pressure'])
            self.assertFalse(run(mode)['follow']['field_chain_stage'])
    def test_no_deadline_inference(self):
        for mode in ('none','payment','generic','delivery','duplicate'):
            self.assertEqual(cut(mode)['conditional_depth'],[0]*4,mode)
        for mode in ('tie','noZone','different','badDate','injected','span','hidden','secondOnly',
                     'firstOnly','hiddenFee','replacement'):
            self.assertEqual(cut(mode,0)['conditional_depth'],[6,6,5,6],mode)
        self.assertEqual(cut('sameGroup',0)['conditional_depth'],[5]*4)
        self.assertEqual(cut('short',0)['conditional_depth'][2],6)
        self.assertEqual(cut('short',1)['conditional_depth'][2],5)
        self.assertEqual(cut('short',2)['conditional_depth'][2],5)
    def test_inconsistency(self):
        self.assertEqual(slim('conflict')['guard_C']['counts']['conflicting_dates'],1)
        self.assertEqual(cut('conflict')['api_depth'],[6,6,5,6])
        self.assertEqual(cut('confirmed')['api_depth'],[6]*4)
        raw=base.observations('later_joint_exact',6460,4580,0)[0]
        for wrong in [['x',1],[True,'a'*32],[66002,'a'*32],[1100,'bad'],[1100,'a'*32],'conflict']:
            x=deepcopy(raw)
            x['record']['pages'][0]['paired'][0]['dd']=wrong
            with self.assertRaises(ValueError):pair.decode(x)
    def test_no_promotion(self):
        for k in MODES:
            d=run(k)
            self.assertEqual(d['paired_windows'],1)
            self.assertFalse(d['confirmed_furnaces'] or d['execution_verified'])
            self.assertIsNone(d['ev_usd'])
            self.assertEqual(d['follow']['joint_deadline']['added_samples'],0)
            self.assertNotRegex(json.dumps(d),r'"dd"|synthshop|maker_|#trade_|"[0-9a-f]{32}"')
            for step in d['follow']['steps']:
                self.assertFalse(step.get('postcheck',{}).get('substitutions',0))

if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,observed_windows=0,clock_cases=clock_oracle(),
        cases={k:slim(k) for k in MODES}),indent=2,sort_keys=True))
