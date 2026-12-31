"""Same synthetic, price-ordered source on the previous and current desktop builds."""
import json,sys,unittest
from grouped_offline import simulate,OUTPUTS,bid,base,patch

RECOVER=('repeat','null','empty','missing','number','filled','seed','wear','own','multi')
REJECT=('no_fifth','buyer_gone','repriced','lost','late','shadow')
KEEP=('sufficient','compatible','room')


class Source:
    def __init__(self,case):
        self.case=case

    def __call__(self,stack,clock,response):
        case=self.case
        def request(key,params,ids,lookup):
            rows=response(key,params,ids,lookup)
            t=clock.now-1700000000
            if ids is not None or t<60:return rows
            if params.get('own'):
                return [bid(4204,name=OUTPUTS[1])] if case=='own' else rows
            out=[]
            # Prices strictly decrease across and within titles. Filtering
            # any list of titles preserves its order before the 100-row cap.
            counts=[95,6,5,5]
            if case=='multi':counts=[87,14,5,5]
            if case=='room':counts=[94,6,5,5]
            if case=='shadow':counts=[95,100,5,5]
            if case=='no_fifth':counts[1]=5
            for i,n in enumerate(OUTPUTS):
                if n not in params['name']:continue
                for k in range(counts[i]):
                    oid=4000+200*i+k
                    r=bid(oid,name=n,price=49000-3000*i-k*10,allow_trade_locked=False,
                          by=f'abcdef03-0000-4000-aaaa-{oid:012d}')
                    if i==1 and case=='multi' and k<9:r['by']=None
                    if i==1 and k==4 and case not in ('multi','sufficient'):
                        if case=='repeat':r['by']=out[-1]['by'].upper()
                        elif case=='missing':del r['by']
                        elif case=='empty':r['by']=''
                        elif case=='number':r['by']=123
                        elif case=='filled':r['filled']=r['amount']
                        elif case=='seed':r['filters']={'paint_seeds':[777]}
                        elif case=='wear':r['filters']={'float_max':.01}
                        elif case=='compatible':r['filters']={'float_max':.95}
                        elif case!='own':r['by']=None
                    if i==1 and k==5 and 139<=t<160:
                        if case=='buyer_gone':continue
                        if case=='repriced':r['price']-=1
                    out.append(r)
            return out[:100]
        stack.enter_context(patch.object(base.wx,'request_once',request))

    def inspect_report(self,q,raw):
        assert 'abcdef03' not in raw
        self.trigger=q.get('group_trigger')
        assert q['verified_buyers']==0 and q['net_ev_usd'] is None and not q['fee_verified']


def compare():
    out={}
    for case in RECOVER+REJECT+KEEP:
        source=Source(case)
        r=simulate({'lost':'missing','late':'late'}.get(case,'crowded'),source)
        out[case]={k:r[k] for k in ('prior_public','trigger','depth','elapsed','mid','status',
                                    'orders','pressure','first_ten','calls')}
        out[case]['schedule']=source.trigger
    return out


class TestCapacity(unittest.TestCase):
    def test_desktop(self):
        for case,r in compare().items():
            with self.subTest(case=case):
                self.assertEqual(r['schedule']['reason'],'row_short' if case in KEEP else 'prefix_short')
                self.assertLessEqual(len(r['calls']),8)
                if case in REJECT:
                    self.assertFalse(r['pressure'])
                    self.assertIsNone(r['first_ten'])
                    self.assertEqual(r['status'],dict(buyer_gone='buyer_short',repriced='terms_short',
                        lost='mid_base_short',late='clock_or_cache').get(case,'first_short'))
                else:
                    self.assertEqual(r['status'],'original_twice')
                    self.assertEqual(r['orders'],[5]*4)
                    self.assertEqual((r['elapsed'],r['mid'],r['first_ten']),(28000,8,6))
                    self.assertTrue(r['pressure'])


if __name__=='__main__':
    if sys.argv[1:]==['--compare']:print(json.dumps(compare(),indent=2))
    else:unittest.main()
