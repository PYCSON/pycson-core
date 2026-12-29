import unittest
import test_wax as t,bridge_probe as p,scope_probe as q,joint_probe as probe
import joint_oracle as oracle,waxjoint

class Joint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r={c:probe.live_path(t,p,q,c) for c in probe.CASES}
        cls.m={k:probe.run(t,p,*k) for k in probe.MATRIX}

    def veto(self,c):
        r=self.r[c]
        self.assertIsNone(r['formal_lock'])
        self.assertEqual(r['state'],'depth_short')
        x=r['checks'][0]['outer_veto']
        self.assertEqual(x['added_buyers'],0)
        self.assertFalse(x['uses_singleton_prices'])
        return x
    def test_adaptive_meter(self):
        for route,lag,ok in [('preset_1_3',1000,True),('preset_1_3',1001,False),
                             ('pilot_1_3',285,True),('pilot_1_3',286,False)]:
            x=self.m['steady',route,lag]
            self.assertEqual(x['status'],'segmented_pressure_only' if ok else 'repeat_outside_30s')
        self.assertEqual(self.m['steady','pilot_1_3',400]['span_ms'],30800)
    def test_pressure_ambiguity(self):
        a,b=[self.m[c,'preset_1_3',400] for c in ('steady','alternating')]
        self.assertEqual(a,b)
        self.assertEqual(a['original_ok'],10)
        self.assertEqual(a['counts'],[5]*4)
        self.assertFalse(a['simultaneous_proven'])
        self.assertEqual(a['fee6'][2],2.935716)
        x,y=[self.m[c,'overlap_1_4',400] for c in ('steady','alternating')]
        self.assertNotEqual(x['observed_digest'],y['observed_digest'])
        self.assertEqual(x['span_ms'],a['span_ms'])
        self.assertEqual(self.veto('alternating')['fixed_witness']['fee6']['negative_worst_read_fourth_upper_usd'],-2.509131)
        self.assertFalse(self.veto('steady')['fixed_witness']['fee6']['joint_stress_excluded'])
    def test_other_titles(self):
        r=self.r['other_drop']['checks'][0]
        self.assertEqual(r['status'],'singleton_fifth_observed')
        z=self.veto('other_drop')['all_initial_mixes']['fee2']
        self.assertEqual(z['separate_stress_excluded'],[False,True])
        self.assertTrue(z['joint_stress_excluded'])
        self.assertTrue(self.veto('other_lost')['fixed_witness']['fee2']['joint_stage_excluded'])
    def test_no_promotion(self):
        for case in ('mid_lost','unknown_price','clock'):
            self.assertNotIn('outer_veto',self.r[case]['checks'][0])
        self.assertEqual(self.r['strict']['state'],'D_observed')
        self.assertEqual(self.r['full']['state'],'D_bracket_only')
        self.assertEqual(self.m['mid_lost','preset_1_3',400]['status'],'original_unverified')
        self.assertEqual(self.veto('binding')['status'],'invalid_unknown')
    def test_mix_reversal(self):
        z=oracle.run()['relaxed_not_ruled_out']
        self.assertEqual(z[6]['read_1_stress'],1175)
        self.assertEqual(z[6]['read_2_stress'],1175)
        self.assertEqual(z[6]['stress'],0)
        self.assertEqual(z[2]['stress'],1500)
    def test_validation(self):
        lots,pair,picked=oracle.fixture()
        self.assertEqual(waxjoint.audit(pair,lots,picked,0)['status'],'timeout_unknown')
        for a in (None,[],[pair[0]]):
            self.assertNotEqual(waxjoint.audit(a,lots,picked)['status'],'complete')
        gross=pair[0]['gross']
        gross.reverse()
        self.assertEqual(waxjoint.audit(pair,lots,picked)['status'],'invalid_unknown')
        gross.reverse()
        gross.pop()
        self.assertEqual(waxjoint.audit(pair,lots,picked)['status'],'invalid_unknown')
    def test_conditional_and_tail(self):
        lots,pair,picked=oracle.fixture()
        for page in pair:
            page['rows'][0][5]=[.32,.36]
        x=waxjoint.audit(pair,lots,picked)
        self.assertTrue(x['fixed_witness']['fee2']['joint_stage_excluded'])
        for page in pair:
            page['gross'].extend([[1,25000]]*80)
            page['raw'][1]['raw']+=80
            page['pages'][0][2]=100
        r=waxjoint.audit(pair,lots,picked)['fixed_witness']['fee2']
        self.assertIsNotNone(r['negative_worst_read_fourth_upper_usd'])
