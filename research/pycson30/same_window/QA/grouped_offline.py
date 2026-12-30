"""From either complete package's same_window directory, exercise the real writer and replay."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'QA'))
from focus319_offline import (Sim,sale,INPUTS,OUTPUTS,bid,app,monitor,base,journal,stream319,
                              catalog,patch,ExitStack,tempfile,json,unittest)


def simulate(case,transport=None):
    clock=Sim(4)
    lots=[sale(i+1,name=INPUTS[0 if i%2 else 1],price=3000+i,
               float=(.16 if i%2 else .4)+i*.00001) for i in range(12)]
    calls=[]
    def mass(key,d):
        calls.append((clock.now,'discover'))
        return {n:dict(listings=[x for x in lots if x['name']==n]) for n in d.values()}
    def response(key,params,ids,lookup):
        t=clock.now-1700000000
        if ids is not None:
            calls.append((clock.now,'check'))
            assert set(ids)=={r['item_id'] for r in lots}
            fresh=[dict(r) for r in lots]
            if t>=120:
                for r in fresh[-2:]:r['price']=2900
            if case in ('missing','flow_lost','split_lost') and 135<=t<150:fresh.pop(0)
            return fresh
        names=params['name']
        assert params['skip']==0
        if params.get('own'):
            assert tuple(names)==OUTPUTS
            calls.append((clock.now,'own'))
            if case=='split_own' and t>=60:return [bid(20,name=OUTPUTS[3])]
            if case=='own' and 147<=t<160:return [bid(20,name=OUTPUTS[3])]
            if case=='late' and 147<=t<160:clock.now+=3
            return []
        calls.append((clock.now,[OUTPUTS.index(n) for n in names]))
        rows=[]
        for i,n in enumerate(OUTPUTS):
            if n not in names:continue
            count=100 if i==0 and t>=60 else 5
            split=case.startswith('split_') and t>=60
            if split:
                count=[84 if case=='split_under' else 85,5,5,
                       5 if case in ('split_exact','split_under') else 6][i]
            for k in range(count):
                oid=1+i*5+k if k<5 else 1000+k
                if split and i==3 and k==4 and case=='split_repeat':oid=777
                if split and i==3 and k==5:
                    if case=='split_gone' and 139<=t<160:continue
                    oid=2000+k
                user=f'abcdef01-ff00-4000-aaaa-{oid:012d}'
                if i==3 and k==4:
                    if case=='blank':user=''
                    if case=='repeat':user='abcdef01-ff00-4000-aaaa-000000000019'
                    if case=='replace' and 139<=t<160:oid=900
                r=bid(oid,name=n,by=user,price=51000-i*5000-k,allow_trade_locked=False)
                if i==3 and k==4 and case=='condition':r['filters']={'paint_seeds':[19]}
                if case.startswith('flow_') and 139<=t<160:
                    target=0 if case=='flow_best' else 4
                    if k==target and (case!='flow_partial' or i!=3):
                        r['filled']=8
                        if i==3:
                            if case=='flow_replaced':r['id']=987
                            if case=='flow_empty':r['filled']=9
                            if case=='flow_price':r['price']-=1
                            if case=='flow_amount':r['amount']=10
                            if case=='flow_lock':r['allow_trade_locked']=True
                            if case=='flow_anonymous':r['by']=None
                            if case=='flow_filter':r['filters']={'float_max':.8}
                if split and i==3 and k==4:
                    if case=='split_null':r['by']=None
                    elif case=='split_missing':del r['by']
                    elif case=='split_type':r['by']=42
                    elif case in ('split_repeat','split_conflict'):r['by']=rows[-1]['by'].upper()
                    elif case=='split_filled':r['filled']=9
                    elif case=='split_seed':r['filters']={'paint_seeds':[19]}
                    elif case=='split_wear':r['filters']={'float_max':.01}
                    elif case=='split_compatible':r['filters']={'float_max':.8}
                    elif case not in ('split_good','split_own'):r['by']=''
                if split and case=='split_anon6' and i==3 and k==5:r['by']=None
                if split and case=='split_flow' and k==3 and 139<=t<160:r['filled']=8
                rows.append(r)
        return rows[:100]
    with tempfile.TemporaryDirectory() as folder,ExitStack() as st:
        root=Path(folder)
        st.enter_context(patch.object(app.Focus,'pair_enabled',True))
        for m in (monitor,base,journal):st.enter_context(patch.object(m,'time',clock))
        st.enter_context(patch.object(base.speed,'mass_info',mass))
        if transport is None:st.enter_context(patch.object(base.wx,'request_once',response))
        else:transport(st,clock,response)
        log=journal.Journal(root,True,60)
        log.activity=clock.bus.activity=stream319.Activity(catalog.KNOWN)
        try:
            monitor.snapshots('offline-fixture',60,0,clock,clock.bus,app.bind(log,clock.bus))
            events=list(clock.bus.q.queue)
            assert all(b[0]-a[0]>=4 for a,b in zip(calls,calls[1:]))
            log.batch(events)
            qs=[app.audit.assess(log.db,i) for i, in log.db.execute("select seq from scan where kind='bids' order by seq")]
            assert len(qs)==4
        finally:log.close()
        app.Replay(root).step()
        raw=(root/'Reports'/'focus4_1.json').read_text('utf8')
        assert 'abcdef01' not in raw and 'offline-fixture' not in raw
        report=json.loads(raw)
        q=qs[2]
        if 'first_groups' in q:
            assert report['last_grouped']==q
            assert 'first_groups' not in qs[3]
        u=q.get('pair4',{})
        if transport is not None:
            transport.link=q.get('bid_link')
            if hasattr(transport,'inspect_report'):transport.inspect_report(q,raw)
        assert 'fill_trace' not in raw
        return dict(reason=q.get('group_trigger',{}).get('reason'),
                    prior_public=[s['public'] for s in qs[1]['first_page']],
                    active=u.get('flow4'),strict=u.get('status'),
                    first_flow=report.get('first_flow4',{}).get('scan'),
                    first_flow_ten=report.get('first_flow_ten',{}).get('scan'),
                    original_increases=u.get('increased_filled'),trigger=qs[1]['depth'],depth=q['depth'],status=u.get('status',q['status']),
                    elapsed=q['bid_end_ms']-q['ask_start_ms'],mid=u.get('midpoint',{}).get('base',{}).get('held'),
                    orders=u.get('original_orders'),pressure='pressure_only' in u,
                    first_groups=q.get('first_groups'),second_groups=u.get('second_groups'),
                    calls=[[t-1700000120,k] for t,k in calls if 1700000120<=t<1700000180],
                    first_ten=report.get('first_pair_ten',{}).get('scan'))


CASES=('crowded','blank','repeat','condition','replace','own','missing','late')
class TestGrouped(unittest.TestCase):
    def test_grouped(self):
        for case,expected in zip(CASES,('original_twice','first_short','first_short','first_short',
                                        'terms_short','self_changed','mid_base_short','clock_or_cache')):
            with self.subTest(case=case):
                r=simulate(case)
                self.assertEqual(r['trigger'],[100,0,0,0])
                self.assertEqual(r['status'],expected)
                self.assertEqual(r['pressure'],case=='crowded')
                self.assertEqual(r['first_ten'],6 if case=='crowded' else None)
                if case=='crowded':
                    self.assertEqual(r['depth'],[100,5,5,5])
                    self.assertEqual(r['orders'],[5]*4)
                    self.assertEqual((r['elapsed'],r['mid']),(28000,8))
                    self.assertEqual([x[1] for x in r['calls']],
                                     ['check',[1,2,3],[0],'own','check',[1,2,3],[0],'own'])
                if case=='missing':self.assertEqual(r['mid'],7)


if __name__=='__main__':
    if sys.argv[1:]==['--compare']:
        print(json.dumps({k:simulate(k) for k in CASES},indent=2))
    else:unittest.main()
