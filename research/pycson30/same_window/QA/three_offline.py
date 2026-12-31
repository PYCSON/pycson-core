"""Read-only simulation. Exercise the actual desktop writer with fake responses."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'QA'))
from focus319_offline import (Sim,sale,INPUTS,OUTPUTS,bid,app,monitor,base,journal,stream319,
                              catalog,patch,ExitStack,tempfile,json)


def simulate(case='ok',enabled=True,leaders=(0,1),delay=0):
    clock=Sim(4 if case=='limited' else 5)
    lots=[sale(i+1,name=INPUTS[0 if i%2 else 1],price=3000+i,
               float=(.16 if i%2 else .4)+i*.00001) for i in range(12)]
    names=[*leaders,*(k for k in range(4) if k not in leaders)]
    calls=[]
    def record(kind):
        phase=int((clock.now-1700000000)//60)
        now=round((clock.now-1700000000)*1000)
        if calls:
            old,end,_=calls[-1]
            assert now-end>=(3000 if phase==old==3 and enabled else 4000)
        if phase==3:clock.now+=delay/1000
        calls.append((phase,round((clock.now-1700000000)*1000),kind))
        return phase
    def mass(key,d):
        record('discover')
        return {n:dict(listings=[x for x in lots if x['name']==n]) for n in d.values()}
    def response(key,params,ids,lookup):
        if ids is not None:
            phase=record('material')
            assert set(ids)=={r['item_id'] for r in lots}
            fresh=[dict(r) for r in lots]
            if phase==3:
                for r in fresh[-2:]:r['price']=2900
                if sum(a==3 and k=='material' for a,b,k in calls)==2:
                    if case=='lost':fresh.pop(0)
                    if case=='rise':
                        for r in fresh[-2:]:r['price']+=1
            return fresh
        group=[OUTPUTS.index(n) for n in params['name']]
        assert params['skip']==0
        own=params.get('own')
        phase=record('own' if own else group)
        if phase==3 and case=='limited':raise base.wx.Limited(405)
        second=phase==3 and sum(a==3 and k=='material' for a,b,k in calls)==2
        if own:
            assert len(group)==4
            return [bid(305,name=OUTPUTS[names[3]])] if case=='self' and second else []
        rows=[]
        for rank,i in enumerate(names):
            if i not in group:continue
            for k in range(100 if phase and (rank<2 or (rank==2 and case=='third_full')) else 5):
                oid=100*rank+k+1
                user=f'abcdef01-ff00-4000-aaaa-{oid:012d}'
                r=bid(oid,name=OUTPUTS[i],by=user,price=51000-5000*rank-k,allow_trade_locked=False)
                if oid==305:
                    if case=='anonymous':r['by']=None
                    if case=='repeated':r['by']=rows[-1]['by']
                    if case=='exhausted':r['filled']=r['amount']
                    if case=='filter':r['filters']={'float_max':.01}
                    if case=='replaced' and second:r['id']=909
                    if case=='gone' and second:continue
                    if case=='price' and second:r['price']-=1
                rows.append(r)
        return rows[:100]
    with tempfile.TemporaryDirectory() as folder,ExitStack() as st:
        root=Path(folder)
        st.enter_context(patch.object(app.Focus,'pair_enabled',True))
        st.enter_context(patch.object(app.Focus,'triple_enabled',enabled,create=True))
        for m in (monitor,base,journal):st.enter_context(patch.object(m,'time',clock))
        st.enter_context(patch.object(base.speed,'mass_info',mass))
        st.enter_context(patch.object(base.wx,'request_once',response))
        log=journal.Journal(root,True,60)
        log.activity=clock.bus.activity=stream319.Activity(catalog.KNOWN)
        try:
            monitor.snapshots('offline-fixture',60,0,clock,clock.bus,app.bind(log,clock.bus))
            events=list(clock.bus.q.queue)
            if case=='limited':
                assert clock.waits[-1]>=407
                assert [e['reason'] for e in events if e['kind']=='cooldown']==['HTTP_429']
                assert sum(a==3 for a,b,k in calls)==2
                assert sum(e['kind']=='bids' for e in events)==3
                return dict(wait=clock.waits[-1],incomplete_written=False)
            log.batch(events)
            qs=[app.audit.assess(log.db,i) for i, in log.db.execute("select seq from scan where kind='bids' order by seq")]
            assert len(qs)==5,(calls,len(qs))
        finally:log.close()
        app.Replay(root).step()
        raw=(root/'Reports'/'focus4_1.json').read_text('utf8')
        assert 'abcdef01' not in raw and 'offline-fixture' not in raw
        q=qs[3]
        if q.get('first_groups'):
            assert json.loads(raw)['last_grouped']==q
            assert not qs[4].get('first_groups')
        u=q.get('pair4',{})
        return dict(status=u.get('status',q['status']),screen=q['status'],
                    elapsed_ms=q['bid_end_ms']-q['ask_start_ms'],depth=q['depth'],
                    first_three=[z['depth'] for z in qs[:3]],
                    calls=[k for a,b,k in calls if a==3],held=u.get('midpoint',{}).get('base',{}).get('held'),
                    orders=u.get('original_orders'),pressure='pressure_only' in u,
                    verified=q['verified_buyers'],net=q['net_ev_usd'])


def compare():
    return dict(regular=simulate(enabled=False),slow=simulate(delay=330),
                normal_latency=simulate(delay=210),swapped=simulate(leaders=(2,1)),
                **{k:simulate(k) for k in ('ok','anonymous','repeated','exhausted','filter','replaced',
                                            'gone','price','self','rise','lost','third_full')})


if __name__=='__main__':
    results=compare()
    for label,r in results.items():
        expected=label in ('ok','normal_latency','swapped')
        assert r['pressure']==expected and r['verified']==0 and r['net'] is None
        if expected:
            assert r['held']==8 and r['orders']==[5]*4 and len(r['calls'])==10
            assert r['calls'][0]==r['calls'][5]=='material'
            assert r['calls'][4]==r['calls'][9]=='own'
            assert r['calls'][1:4]==r['calls'][6:9]
            assert r['elapsed_ms']<=30000
    assert results['regular']['first_three']==results['ok']['first_three']
    assert results['regular']['depth']==[100,0,0,0]
    assert results['ok']['depth']==[100,100,5,5]
    assert results['rise']['status']=='mid_supplement_short'
    assert results['lost']['status']=='mid_base_short'
    assert results['self']['status']=='self_changed'
    assert results['slow']['elapsed_ms']>30000
    print(json.dumps(dict(synthetic=results,limited=simulate('limited')),indent=2))
