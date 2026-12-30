"""Run the same capped synthetic order book on two complete desktop builds."""
import json,sys,unittest
from grouped_offline import simulate

RECOVER=('blank','missing','type','null','repeat','filled','seed','wear','own')
CONTROLS=('exact','anon6','gone','lost','under','good','compatible','flow','conflict')

def compare():
    out={}
    for mode in RECOVER+CONTROLS:
        row=simulate('split_'+mode)
        summary={k:row[k] for k in ('prior_public','trigger','reason','depth','elapsed','mid',
                                    'status','orders','first_ten','first_flow_ten','pressure','calls')}
        for key in ('original_with_balance','below_best'):
            summary[key]=(row['active'] or {}).get(key)
        out[mode]=summary
    return out


class TestSplit(unittest.TestCase):
    def test_split(self):
        for mode,r in compare().items():
            with self.subTest(mode=mode):
                route=mode not in ('under','good','compatible','conflict')
                self.assertEqual(r['prior_public'],[84 if mode=='under' else 85,5,5,5])
                self.assertEqual(r['trigger'][-1],5 if mode=='good' else 4)
                self.assertEqual(r['reason'],'eligible_short' if route else None)
                if mode in RECOVER or mode in ('lost','gone','flow'):
                    self.assertEqual(r['elapsed'],28000)
                    self.assertEqual([k for t,k in r['calls']],
                                     ['check',[3],[0,1,2],'own','check',[3],[0,1,2],'own'])
                    self.assertEqual(r['depth'],[85,5,5,5])
                    self.assertEqual(r['mid'],7 if mode=='lost' else 8)
                expected={'exact':'first_short','anon6':'first_short','under':'first_short',
                          'conflict':'first_short','gone':'buyer_short','lost':'mid_base_short',
                          'flow':'terms_short'}.get(mode,'original_twice')
                self.assertEqual(r['status'],expected)
                complete=expected=='original_twice'
                self.assertEqual(r['pressure'],complete)
                self.assertEqual(r['first_ten'],6 if complete else None)
                self.assertEqual(r['first_flow_ten'],6 if mode=='flow' else None)
                if complete:self.assertEqual(r['orders'],[5]*4)
                if mode=='flow':
                    self.assertEqual(r['orders'],[4]*4)
                    self.assertEqual(r['original_with_balance'],[5]*4)
                    self.assertEqual(r['below_best'],[1]*4)
                if mode=='gone':self.assertEqual(r['orders'],[5,5,5,4])


if __name__=='__main__':
    if sys.argv[1:]==['--compare']:print(json.dumps(compare(),indent=2))
    else:unittest.main()
