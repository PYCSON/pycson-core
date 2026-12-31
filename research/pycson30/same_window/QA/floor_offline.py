"""No network. Exercise the packaged desktop writer with a narrow first book."""
from grouped_offline import simulate,base,OUTPUTS,app,patch
import json


class Response:
    def __init__(self,case,enabled):
        self.case=case
        self.enabled=enabled

    def __call__(self,stack,clock,response):
        stack.enter_context(patch.object(app.Focus,'floor_enabled',self.enabled,create=True))
        stack.enter_context(patch.object(app.Focus,'triple_enabled',True))
        case=self.case
        def request(key,params,ids,lookup):
            rows=response(key,params,ids,lookup)
            t=clock.now-1700000000
            if not 120<=t<160:return rows
            if ids is not None:
                if case=='no_pair':
                    for i,r in enumerate(rows[-2:]):r['price']=3010+i
                if 135<=t<150:
                    if case=='lost':rows.pop(10)
                    if case=='base_lost':rows.pop(2)
                return rows
            if params.get('own'):
                if case=='late' and t>=147:clock.now+=3
                return rows
            if OUTPUTS[0] not in params['name']:return rows
            second=t>=139
            # Seven rows, one duplicate and one unattributable account.
            rows=rows[:7]
            for i,r in enumerate(rows):r['id']=701+i
            rows[5]['by']=rows[0]['by'].upper()
            rows[6]['by']=None
            if case=='tight':rows[4]['filters']={'float_max':.28}
            elif case=='between':rows[4]['filters']={'float_max':.291}
            elif case=='plain':pass
            elif case=='two':rows[3]['by']=rows[4]['by']=None
            elif case=='filter':rows[4]['filters']={'paint_seeds':[4]}
            elif case=='duplicate':rows[4]['by']=rows[2]['by']
            elif case=='type':rows[4]['by']=12
            elif case=='missing':del rows[4]['by']
            elif case=='blank':rows[4]['by']=''
            elif case=='new' and second:rows[4]['id']=791
            else:rows[4]['filled']=rows[4]['amount']
            if second and case=='repriced':rows[0]['price']-=1
            return rows
        stack.enter_context(patch.object(base.wx,'request_once',request))

    def inspect_report(self,q,raw):
        self.data=dict(first_public=q['first_page'][0]['public'],
                       status=q.get('wear_screen',{}).get('status'),gap=q.get('b_depth'),
                       saved=json.loads(raw).get('first_near4',{}).get('scan'))
        assert all(k not in raw for k in ('first_curve','"retention"','abcdef01','offline-fixture'))


def run(case,enabled):
    t=Response(case,enabled)
    r=simulate('crowded',t)
    return {
        **t.data,'read':r['status'],'calls':len(r['calls']),
        **{k:r[k] for k in ('mid','orders','pressure','elapsed','first_ten')}}


def main():
    cases='tight between empty duplicate missing type blank filter new repriced lost base_lost late no_pair two plain'.split()
    out={k:[run(k,False),run(k,True)] for k in cases}
    for k,(a,b) in out.items():
        assert a['first_public']==b['first_public']==7
        assert b['elapsed']<=30000 or k=='late'
        if k=='plain':
            assert b['pressure'] and b['first_ten']==6 and b['orders']==[5]*4
            assert all(a[x]==b[x] for x in a if x!='gap')
            continue
        assert not b['pressure'] and not b['first_ten']
        d=b['gap']
        if k=='no_pair':
            assert d['status']=='no_material_pair'
            continue
        if k=='late':
            assert d is None and b['read']=='clock_or_cache'
            continue
        assert d['first']==([3,5,5,5] if k=='two' else [4,5,5,5])
        assert d['b_pairs']==5 and not d['ten_locked']
        if k in ('lost','base_lost','late','two'):
            assert 'second' not in d and not b['saved']
            continue
        assert b['saved']==6 and b['mid']==8
        assert d['second']==([5]*4 if k=='new' else [4,5,5,5])
        assert d['unchanged_top5']==([3,5,5,5] if k=='repriced' else [4,5,5,5])
    assert out['tight'][0]['read']=='original_twice' and out['tight'][1]['read']=='no_shared_support'
    assert out['between'][1]['status']=='outer_only'
    assert out['between'][1]['read']=='outer_only'
    assert out['two'][1]['calls']==4 and out['empty'][1]['calls']==8
    print(json.dumps(out,indent=2))


if __name__=='__main__':main()
