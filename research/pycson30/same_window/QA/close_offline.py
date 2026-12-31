"""Synthetic, sequential requests through the packaged desktop writer and replay."""
from focus319_offline import (Sim,sale,INPUTS,OUTPUTS,bid,app,monitor,base,journal,
                              stream319,catalog,patch,ExitStack,tempfile,json,Path)


def simulate(case,enabled=True):
    clock=Sim(3)
    lots=[sale(i+1,name=INPUTS[0 if i%2 else 1],price=3000+i,
               float=(.16 if i%2 else .4)+i*.00001) for i in range(12)]
    times=[]
    calls=[]
    def tick(kind):
        if clock.now>=1700000120:
            calls.append(kind)
            times.append(round((clock.now-1700000120)*1000))
            if case=='delay':clock.now+=.2
            if case=='budget':clock.now+=.31
        return calls.count(kind)
    def mass(key,d):
        tick('discover')
        return {n:dict(listings=[x for x in lots if x['name']==n]) for n in d.values()}
    def response(key,params,ids,lookup):
        if ids is not None:
            n=tick('material')
            assert set(ids)=={r['item_id'] for r in lots}
            rows=[dict(r) for r in lots]
            if n:
                for r in rows[-2:]:r['price']=2900
            if n==2 and case=='mid':rows.pop(0)
            if n==3:
                if case=='base':rows.pop(0)
                if case in ('extra','near_lost'):rows.pop(10)
                if case=='spare':rows.pop(9)
                if case=='higher':rows[10]['price']+=1
                if case=='lower':rows[10]['price']-=100
                if case=='float':rows[1]['float']+=.001
                if case=='hold':rows[0]['delivery']='hold'
                if case=='duplicate':rows.append(dict(rows[0]))
                if case=='new_id':rows[10]['item_id']='55555'
                if case=='late':clock.now+=2.1
                if case=='limited':raise base.wx.Limited(405)
            return rows[::-1]
        assert tuple(params['name'])==OUTPUTS
        if params.get('own'):
            tick('own')
            return []
        n=tick('book')
        rows=[]
        for i,name in enumerate(OUTPUTS):
            for j in range(5):
                k=5*i+j+1
                r=bid(k,name=name,price=36000-j,allow_trade_locked=False,
                      by=f'abcdef01-ff00-4000-aaaa-{k:012d}')
                if k==5 and n==1 and case.startswith('near'):r['by']=None
                if k==5 and n==2 and case=='order':r['id']=777
                rows.append(r)
        return rows
    with tempfile.TemporaryDirectory() as folder,ExitStack() as st:
        root=Path(folder)
        for name in ('pair','triple','floor','close'):
            st.enter_context(patch.object(app.Focus,name+'_enabled',enabled or name!='close',create=True))
        for m in (monitor,base,journal):st.enter_context(patch.object(m,'time',clock))
        st.enter_context(patch.object(base.speed,'mass_info',mass))
        st.enter_context(patch.object(base.wx,'request_once',response))
        log=journal.Journal(root,True,60)
        log.activity=clock.bus.activity=stream319.Activity(catalog.KNOWN)
        try:
            monitor.snapshots('offline-fixture',60,0,clock,clock.bus,app.bind(log,clock.bus))
            events=list(clock.bus.q.queue)
            assert all(b-a>=4000 for a,b in zip(times,times[1:]))
            if case=='limited' and enabled:
                assert len([r for r in events if r['kind']=='bids'])==2
                assert clock.waits[-1]>=407
                return dict(cooldown=clock.waits[-1],incomplete_written=False)
            log.batch(events)
        finally:log.close()
        app.Replay(root).step()
        raw=(root/'Reports'/'focus4_1.json').read_text('utf8')
        assert all(k not in raw for k in ('offline-fixture','abcdef01','"states"','first_curve'))
        report=json.loads(raw)
        q=report['latest']
        assert q['scan']==6 and not q['execution_verified'] and not q['fee_verified']
        u=q.get('pair4',{})
        return dict(times=times,reads=calls,elapsed=q['bid_end_ms']-q['ask_start_ms'],
                    status=u.get('status',q['status']),end=u.get('closing'),orders=u.get('original_orders'),
                    pressure='pressure_only' in u,near=report.get('first_near4',{}).get('scan'),
                    first=report.get('first_pair_ten',{}).get('scan'),cost=q.get('wear_screen',{}).get('face_mills'))


def main():
    cases='ok delay budget late limited base extra higher lower float hold duplicate new_id spare order mid near near_lost'.split()
    results={k:[simulate(k,False),simulate(k)] for k in cases}
    for case,(old,new) in results.items():
        if case=='limited':continue
        if case in ('ok','delay','lower','spare'):
            assert new['first']==6 and new['pressure'] and new['orders']==[5]*4
            assert new['cost']==old['cost'] and new['end']['bracketed_items']==10
        else:assert not new['first'] and not new['pressure'],(case,new)
        if case in ('base','extra','higher','float','hold','duplicate','new_id'):
            assert old['first']==6 and new['status'].startswith('close_')
        assert bool(new['near'])==(case=='near')
    assert results['budget'][1]['status']=='close_no_budget_or_missing'
    assert results['late'][1]['status']=='clock_or_cache'
    assert results['ok'][1]['reads']==['discover','material','book','own','material','book','own','material']
    assert results['lower'][1]['end']['supplements']['lower_at_original_cost']==1
    print(json.dumps(results,indent=2))


if __name__=='__main__':main()
