"""Paired synthetic sessions. No network. Run from the full package same_window."""
from focus319_offline import (Sim,sale,INPUTS,OUTPUTS,bid,app,monitor,base,journal,
                              stream319,catalog,patch,ExitStack,tempfile,json,Path)


def simulate(case,enabled,*,probe=None):
    rounds=5 if case=='chain' else 2
    clock=Sim(rounds)
    lots=[sale(i+1,name=INPUTS[i%2],price=3100+i,float=(.4 if i%2 else .16)+i*.00001)
          for i in range(10)]
    extra=[sale(710001+i,name=INPUTS[0],price=2600+i,float=.165+i*.001) for i in range(2)]
    if case=='one':extra=extra[:1]
    if probe:probe.setup(lots,extra)
    trace=[[] for _ in range(rounds)]
    gap={'fast':.2,'missed':.6,'edge':.85,'late':.88}.get(case,.6)
    def tick(kind):
        j=len(clock.waits)
        seq=trace[j]
        if seq:assert clock.now-seq[-1][1]>=3.99999
        clock.now+=.2 if j and case=='blind' else gap
        seq.append((kind,clock.now))
        return j,sum(k==kind for k,_ in seq)
    def mass(key,d):
        j,_=tick('discover')
        rows=lots+extra if j else lots
        return {n:dict(listings=[r for r in rows if r['name']==n]) for n in d.values()}
    def response(key,params,ids,lookup):
        if ids is not None:
            j,m=tick('items')
            rows=[dict(r) for r in lots+extra if r['item_id'] in ids]
            if j:
                if case=='no_quote':rows=rows[:10]
                if case=='identity' and m==1:
                    for r in rows[10:]:r['float']+=.02
                if case=='mid' and m==2:rows.pop(0)
                if case=='tail' and m==3:rows.pop(0)
                if case=='rise' and m==3:rows[-1]['price']+=1
                if case=='limited' and m==3:raise base.wx.Limited(405)
                if case=='cut':rows[8]['price']=2600
            if probe:probe.material(j,m,rows)
            return rows
        assert tuple(params['name'])==OUTPUTS
        if params.get('own'):
            tick('own')
            return []
        j,n=tick('public')
        rows=[]
        for i,name in enumerate(OUTPUTS):
            for k in range(5):
                oid=1+5*i+k
                row=bid(oid,name=name,price=35000-k-j,allow_trade_locked=False,
                        by=f'abcdef01-ff00-4000-aaaa-{oid:012d}')
                if j and oid==5:
                    if case=='replace' and n==2:row['id']=811
                    if case=='blank' and n==1:row['by']=''
                    if case=='duplicate':row['by']=rows[0]['by'].upper()
                    if case=='exhausted':row['filled']=row['amount']
                    if case=='condition':row['filters']={'float_max':.23}
                rows.append(row)
        if probe:probe.book(j,n,rows)
        return rows
    wait=clock.wait
    def hints(s):
        if s>4 and not clock.waits:
            if case=='epoch':clock.bus.epoch+=1
            if case not in ('missed','blind'):
                emit=clock.bus.activity.forward(clock.bus.put)
                for x in extra[:1 if case=='cut' else 2]:
                    row=dict(kind='new',ts=clock.now+.1,name=x['name'],id=x['item_id'],
                             mills=10,delivery='instant',wear=x['float'],paint=x['paint_index'])
                    emit(row)
                    if case=='removed':emit(dict(row,kind='removed',ts=clock.now+.2))
        return wait(s)
    with tempfile.TemporaryDirectory() as folder,ExitStack() as st:
        root=Path(folder)
        for name in ('pair','triple','floor','close','recheck'):
            st.enter_context(patch.object(app.Focus,name+'_enabled',enabled or name!='recheck',create=True))
        for m in (monitor,base,journal):st.enter_context(patch.object(m,'time',clock))
        st.enter_context(patch.object(clock,'wait',hints))
        st.enter_context(patch.object(base.speed,'mass_info',mass))
        st.enter_context(patch.object(base.wx,'request_once',response))
        log=journal.Journal(root,True,60)
        log.activity=clock.bus.activity=stream319.Activity(catalog.KNOWN)
        try:
            monitor.snapshots('offline-fixture',60,0,clock,clock.bus,app.bind(log,clock.bus))
            events=list(clock.bus.q.queue)
            if case=='limited' and enabled:
                assert len([e for e in events if e['kind']=='bids'])==1 and clock.waits[-1]>=407
                return dict(cooldown=clock.waits[-1])
            log.batch(events)
            q=app.audit.assess(log.db,4)
            steps=[app.audit.assess(log.db,i*2).get('recheck',{}).get('step',0)
                   for i in range(1,rounds+1)]
        finally:log.close()
        app.Replay(root).step()
        raw=(root/'Reports'/'focus4_1.json').read_text('utf8')
        assert all(k not in raw for k in ('abcdef01','710001','710002','offline-fixture','"states"'))
        report=json.loads(raw)
        if probe:
            probe.report=report
            probe.replay(root,report['latest'])
        assert not q['execution_verified'] and not q['fee_verified'] and q['net_ev_usd'] is None
        u=q.get('pair4',{})
        w=q.get('wear_screen',{})
        return dict(status=u.get('status',q['status']),steps=steps,requests=[k for k,_ in trace[1]],
                    elapsed=q['bid_end_ms']-q['ask_start_ms'],recheck=q.get('recheck'),
                    first=report.get('first_pair_ten',{}).get('scan'),arrivals=q.get('arrivals'),
                    orders=u.get('original_orders'),bracket=u.get('closing',{}).get('bracketed_items'),
                    price=w.get('two_mills'),base_count=w.get('base_count'),pressure='pressure_only' in u,
                    first_bid=u.get('first_prices',[[None]])[0][0])


CASES='fast chain edge late cut one missed blind epoch removed no_quote identity mid tail rise limited replace blank duplicate exhausted condition'.split()


def main():
    out={k:[simulate(k,False),simulate(k,True)] for k in CASES}
    for k,(a,b) in out.items():
        if k=='limited':continue
        if k in ('chain','edge','cut','one'):
            assert not a['pressure'] and b['pressure'] and b['first']==4,(k,a,b)
            if k=='one':
                assert b['base_count']==9 and b['price']==5708
            else:assert b['base_count']==8 and b['price']==(5200 if k=='cut' else 5201)
            assert b['first_bid']==34999 and b['orders']==[5]*4 and b['bracket']==10
            assert b['arrivals']['selected']==(1 if k in ('cut','one') else 2)
            assert b['requests']==['items','public','own','items','public','own','items']
        elif k=='fast':assert a==b and b['pressure']
        else:assert not b['pressure'] and not b['first'],(k,b)
    assert out['chain'][1]['steps']==[0,1,2,3,0]
    assert out['blind'][0]['first']==4 and out['blind'][1]['status']=='outer_only'
    assert out['epoch'][1]['steps']==[0,0]
    print(json.dumps(out,indent=2))


if __name__=='__main__':main()
