"""Run on either desktop package. All market responses and clocks are synthetic."""
from grouped_offline import simulate,base,OUTPUTS,patch
import sys,json,unittest

MODES=('higher','lower','two_products','reachable','not_full','no_sixth','anonymous',
       'repeat','exhausted','wrong_wear','vanished','mid_lost','price_changed','late')


class Transport:
    def __init__(self,mode):
        self.mode=mode

    def __call__(self,stack,clock,response):
        mode=self.mode
        def request(key,params,ids,lookup):
            t=clock.now-1700000000
            rows=response(key,params,ids,lookup)
            if t<60:return rows
            if ids is not None:
                if mode=='mid_lost' and 135<=t<150:rows.pop(0)
                return rows
            if params.get('own'):
                if mode=='late' and 147<=t<160:clock.now+=3
                return rows
            if mode=='not_full':rows=rows[1:]
            for row in rows:
                k=row['id']
                if k==20:
                    row['filters']=({'float_max':.19} if mode=='lower' else
                                    {'float_min':.19 if mode=='reachable' else .22})
                if k==15 and mode=='two_products':row['filters']={'float_min':.30}
                if k==2005:
                    if mode=='anonymous':row['by']=None
                    if mode=='repeat':row['by']=next(x['by'] for x in rows if x['id']==19)
                    if mode=='exhausted':row['filled']=row['amount']
                    if mode=='wrong_wear':row['filters']={'float_min':.225}
                    if mode=='price_changed' and 139<=t<160:row['price']-=1
            if mode=='two_products' and OUTPUTS[2] in params['name'] and len(params['name'])<4:
                # An extra row is below the merged price cutoff.
                r=next(x for x in rows if x['id']==15)
                rows.append(dict(r,id=2077,by='abcdef01-ff00-4000-aaaa-000000002077',
                                 filters=None,price=35000))
            if mode=='no_sixth' or (mode=='vanished' and 139<=t<160):
                rows=[r for r in rows if r['id']!=2005]
            return rows
        stack.enter_context(patch.object(base.wx,'request_once',request))

    def inspect_report(self,q,raw):
        t=q.get('group_trigger',{})
        self.seen=dict(unrestricted=t.get('closest'),material=t.get('material_closest'),
                       support=q.get('pair4',{}).get('support'),
                       normalized_mean=q.get('wear_screen',{}).get('normalized_mean'))


def compare():
    out={}
    for mode in MODES:
        tr=Transport(mode)
        result=simulate('split_good',tr)
        out[mode]=dict(tr.seen,**{k:result[k] for k in ('status','reason','prior_public','mid',
                              'orders','first_ten','pressure','elapsed','calls')})
    return out


class TestRange(unittest.TestCase):
    def test_four_rounds(self):
        for mode,r in compare().items():
            with self.subTest(mode=mode):
                routed=mode not in ('reachable','not_full')
                ok=mode in ('higher','lower','two_products','reachable')
                self.assertEqual(r['pressure'],ok)
                self.assertEqual(r['first_ten'],6 if ok else None)
                self.assertEqual(r['reason'],'material_short' if routed else None)
                self.assertEqual(r['elapsed'],31000 if mode=='late' else 28000 if routed else 24000)
                if routed:
                    self.assertEqual(r['unrestricted'],[85,5,5,5])
                    two=mode=='two_products'
                    self.assertEqual(r['material'],[85,5,4 if two else 5,4])
                    part=[[2,3],[0,1]] if two else [[3],[0,1,2]]
                    self.assertEqual([k for t,k in r['calls']],['check',*part,'own']*2)
                if ok:
                    self.assertEqual((r['mid'],r['orders'],r['support']),(8,[5]*4,'ten'))
                elif mode=='vanished':self.assertEqual(r['status'],'buyer_short')
                elif mode=='mid_lost':self.assertEqual((r['status'],r['mid']),('mid_base_short',7))
                elif mode=='price_changed':self.assertEqual(r['status'],'terms_short')
                elif mode=='late':self.assertEqual(r['status'],'clock_or_cache')
                else:self.assertEqual(r['support'],'eight_outer_only')


if __name__=='__main__':
    if sys.argv[1:]==['--compare']:print(json.dumps(compare(),indent=2))
    else:unittest.main()
