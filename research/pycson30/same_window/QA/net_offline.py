"""Two builds, identical synthetic responses. Do not infer any market return."""
from grouped_offline import simulate,base,OUTPUTS,bid,patch
import json,sys,unittest

MODES=('wear','mix','flat','concentrated','same_buyer','anonymous','exhausted',
       'unsupported','self','unreachable','late_only','vanished','repriced',
       'mid_lost','mid_rise','spare_lost','timeout')


class Transport:
    def __init__(self,mode):
        self.mode=mode

    def __call__(self,stack,clock,response):
        mode=self.mode
        def request(key,params,ids,lookup):
            rows=response(key,params,ids,lookup)
            t=clock.now-1700000000
            if ids is not None:
                # A retained AUG outside the fixed eight. Its normalized
                # wear is .85, compared with approximately .40 for the rest.
                rows[9]['float']=.34
                if 135<=t<150:
                    if mode=='mid_lost':rows.pop(9)
                    if mode=='mid_rise':rows[9]['price']+=1
                    if mode=='spare_lost':rows.pop(10)
                return rows
            if t<120 or t>=160:return rows
            if params.get('own'):
                if mode=='timeout' and t>=147:clock.now+=3
                if mode=='self':return [bid(700+k,name=OUTPUTS[3]) for k in range(5)]
                return rows
            for r in rows:
                r['price']=32000 if mode!='mix' or r['name'] in OUTPUTS[:2] else 44000
            second=t>=139
            if (OUTPUTS[3] not in params['name'] or mode in ('mix','flat')
                or mode=='late_only' and not second):return rows
            high=[]
            for k in range(5):
                who=0 if mode=='same_buyer' else k
                user=f'abcdef02-ff00-4000-aaaa-{who:012d}'
                r=bid(700+k,name=OUTPUTS[3],by=user,allow_trade_locked=False,
                      filters={'float_min':.212},price=50000-k*10)
                if mode=='concentrated':r['price']+=50000
                if mode=='anonymous':r['by']=None
                if mode=='exhausted':r['filled']=r['amount']
                if mode=='unsupported':r['filters']['paint_seeds']=[19]
                if mode=='unreachable':r['filters']={'float_min':.24}
                if mode=='vanished' and second and k==4:continue
                if mode=='repriced' and second and k==4:r['price']-=1
                high.append(r)
            return high+rows
        stack.enter_context(patch.object(base.wx,'request_once',request))

    def inspect_report(self,q,raw):
        assert 'abcdef02' not in raw
        w=q.get('wear_screen',{})
        u=q.get('pair4',{})
        self.data={k:w.get(k) for k in ('selection','face_mills','gallery','base_count','normalized_mean')}
        self.data.update(pressure_only=u.get('pressure_only'),fee_verified=q['fee_verified'],
                         verified_buyers=q['verified_buyers'],net_ev_usd=q['net_ev_usd'])


def compare():
    out={}
    for mode in MODES:
        tr=Transport(mode)
        r=simulate('crowded',tr)
        out[mode]=dict(tr.data,status=r['status'],elapsed=r['elapsed'],mid=r['mid'],
                       orders=r['orders'],first_ten=r['first_ten'],calls=len(r['calls']))
    return out


class TestDecision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results=compare()

    def test_improvement(self):
        for mode in ('wear','mix','spare_lost'):
            r=self.results[mode]
            self.assertEqual((r['status'],r['base_count'],r['gallery'],r['face_mills']),
                             ('original_twice',9,4,29937))
            self.assertEqual(r['orders'],[5]*4)
            self.assertTrue(r['selection']['changed'])
            self.assertTrue(r['pressure_only'][0]['stress_line'])
        self.assertEqual(self.results['wear']['pressure_only'][0]['net234'][1],1.436416)

    def test_no_upgrade(self):
        for mode in MODES[2:11]:
            r=self.results[mode]
            self.assertFalse(r['selection']['changed'],mode)
            self.assertEqual(r['face_mills'],29828)
            self.assertFalse(r['pressure_only'][0]['stage'])

    def test_no_switch(self):
        for mode,status in [('vanished','buyer_short'),('repriced','terms_short'),
                            ('mid_lost','mid_supplement_short'),('mid_rise','mid_supplement_short'),
                            ('timeout','clock_or_cache')]:
            r=self.results[mode]
            self.assertEqual(r['status'],status)
            if mode!='timeout':self.assertEqual(r['face_mills'],29937)
            self.assertIsNone(r['pressure_only'])

    def test_no_confirmation(self):
        for r in self.results.values():
            self.assertIsNone(r['net_ev_usd'])
            self.assertEqual(r['verified_buyers'],0)
            self.assertFalse(r['fee_verified'])


if __name__=='__main__':
    if sys.argv[1:]==['--compare']:print(json.dumps(compare(),indent=2))
    else:unittest.main()
