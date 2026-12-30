"""Replay a short-lived complement on the same synthetic capped market in both builds."""
from grouped_offline import simulate,base,sale,INPUTS,OUTPUTS,patch,stream319
import json,sys,unittest

MODES=('two','one','orphan','removed','absent','locked','duplicate','wear',
       'same_bucket','mid_lost','mid_cost','short_book','arrived_late','late_http')


class Transport:
    def __init__(self,mode):
        self.mode=mode
        self.sizes=[]
        self.lots=[sale(700001+i,name=INPUTS[0],price=2220+i,float=.255+i*.005)
                   for i in range(2)]
        if mode=='one':self.lots=[dict(self.lots[0],float=.34)]
        if mode=='same_bucket':self.lots[1]['float']=.255

    def __call__(self,stack,clock,response):
        mode=self.mode
        wait=clock.wait
        when=1700000000+(122 if mode=='arrived_late' else 107)
        def inject(s):
            if clock.now<when<=clock.now+s:
                end=clock.now+s
                count=len(clock.waits)
                wait(when-clock.now)
                del clock.waits[count:]
                clock.stop=False
                emit=clock.bus.activity.forward(clock.bus.put)
                for r in self.lots:
                    row=dict(kind='update' if mode=='orphan' else 'new',ts=when,
                             name=r['name'],id=r['item_id'],mills=10,delivery='instant',
                             wear=r['float'],paint=r['paint_index'])
                    emit(row)
                    if mode=='removed':emit(dict(row,kind='removed'))
                s=end-clock.now
                if s==0:return False
            return wait(s)
        stack.enter_context(patch.object(clock,'wait',inject))
        def request(key,params,ids,lookup):
            t=clock.now-1700000000
            if ids is None:
                rows=response(key,params,ids,lookup)
                for r in rows:
                    if r['name']==OUTPUTS[3] and r['id']==2005:
                        # Only the fifth eligible FAMAS order needs a higher float.
                        r['filters']={'float_min':.22}
                        if mode=='short_book' and 139<=t<160:r['by']=None
                if mode=='late_http' and 147<=t<160:clock.now+=3
                return rows
            original=[i for i in ids if int(i)<700001]
            rows=response(key,params,original,lookup)
            for r in rows:r['price']=2999+int(r['item_id'])
            if 120<=t<160:
                self.sizes.append(len(ids))
                extra=[dict(r) for r in self.lots if r['item_id'] in ids]
                if extra:
                    if mode=='absent' or (mode=='mid_lost' and t>130):extra.pop()
                    elif mode=='locked':extra[-1]['unlock_at']=123
                    elif mode=='duplicate':extra.append(extra[-1])
                    elif mode=='wear':extra[-1]['float']=.265
                    elif mode=='mid_cost' and t>130:extra[-1]['price']+=1
                rows.extend(extra)
            return rows
        stack.enter_context(patch.object(base.wx,'request_once',request))

    def inspect_report(self,q,raw):
        assert '700001' not in raw and '700002' not in raw
        w=q.get('wear_screen',{})
        self.info=dict(first_arrival=json.loads(raw).get('first_arrival_ten',{}).get('scan'),
                       arrivals=q.get('arrivals'),base=w.get('base_count'),cost=w.get('two_mills'),
                       support=q.get('pair4',{}).get('support'),sizes=self.sizes)

def compare():
    out={}
    for mode in MODES:
        tr=Transport(mode)
        r=simulate('split_blank',tr)
        out[mode]=dict(tr.info,status=r['status'],elapsed=r['elapsed'],mid=r['mid'],
                       orders=r['orders'],pressure=r['pressure'],first_ten=r['first_ten'],calls=len(r['calls']))
    return out


class TestDesktop(unittest.TestCase):
    def test_four_rounds(self):
        for mode,r in compare().items():
            with self.subTest(mode=mode):
                ok=mode in ('one','two')
                self.assertEqual(r['calls'],8)
                self.assertEqual(r['pressure'],ok)
                self.assertEqual(r['first_ten'],6 if ok else None)
                self.assertEqual(r['first_arrival'],r['first_ten'])
                self.assertEqual(r['elapsed'],31000 if mode=='late_http' else 28000)
                if ok:
                    n=1 if mode=='one' else 2
                    self.assertEqual((r['mid'],r['orders'],r['base']),(8,[5]*4,10-n))
                    self.assertEqual(r['sizes'],[12+n]*2)
                    self.assertEqual(r['cost'],5228 if n==1 else 4441)
                    self.assertEqual(r['arrivals'],dict(requested=n,verified_at_B=n,selected=n))
                elif mode in ('mid_lost','mid_cost'):self.assertEqual(r['status'],'mid_supplement_short')
                elif mode=='short_book':self.assertEqual(r['status'],'buyer_short')
                elif mode=='late_http':self.assertEqual(r['status'],'clock_or_cache')
                else:
                    self.assertEqual(r['support'],'eight_outer_only')
                    if mode in ('arrived_late','orphan','removed'):self.assertEqual(r['sizes'],[12,12])
                    else:self.assertEqual(r['arrivals']['verified_at_B'],2 if mode=='same_bucket' else 1)


if __name__=='__main__':
    if sys.argv[1:]==['--compare']:print(json.dumps(compare(),indent=2))
    else:unittest.main()
