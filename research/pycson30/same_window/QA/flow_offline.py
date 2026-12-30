"""Same synthetic four-round desktop session on either package."""
from grouped_offline import simulate
import json,sys,unittest


def compare():
    keys=('elapsed','mid','orders','original_increases','strict','first_ten',
          'first_flow','first_flow_ten','active','pressure')
    out={}
    for mode in ('crowded','flow_fifth','flow_best','flow_partial','flow_replaced',
                 'flow_empty','flow_price','flow_amount','flow_lock','flow_filter',
                 'flow_anonymous','flow_lost'):
        row=simulate(mode)
        out[mode]={k:row[k] for k in keys}
    return out


class Session(unittest.TestCase):
    def test_four_rounds(self):
        cases=compare()
        for mode,r in cases.items():
            with self.subTest(mode=mode):
                complete=mode in ('flow_best','flow_fifth')
                self.assertEqual(r['first_ten'],6 if mode=='crowded' else None)
                self.assertEqual(r['first_flow_ten'],6 if complete else None)
                self.assertEqual(r['first_flow'],r['first_flow_ten'])
                self.assertEqual(r['pressure'],mode=='crowded')
                self.assertEqual(r['elapsed'],28000)
                flow=r['active']
                self.assertEqual('pressure_only' in flow,complete)
                if complete:
                    self.assertEqual(r['strict'],'terms_short')
                    self.assertEqual(r['orders'],[4]*4)
                    self.assertEqual(r['mid'],8)
                    self.assertEqual(flow['status'],'four_moving')
                    self.assertEqual(flow['original_with_balance'],[5]*4)
                    self.assertEqual(flow['min_remaining_second'],[1]*4)
                    self.assertEqual(flow['below_best'],[int(mode=='flow_fifth')]*4)
                    self.assertEqual(len(flow['pressure_only']),2)
                elif mode=='flow_lost':
                    self.assertEqual(r['mid'],7)
                    self.assertEqual(flow['status'],'materials_unproven')
                elif mode=='crowded':self.assertEqual(flow['status'],'unchanged')
                elif mode=='flow_partial':self.assertEqual(flow['status'],'partial')
                else:self.assertEqual(flow['status'],'original_short')


if __name__=='__main__':
    if sys.argv[1:]==['--compare']:print(json.dumps(compare(),indent=2))
    else:unittest.main()
