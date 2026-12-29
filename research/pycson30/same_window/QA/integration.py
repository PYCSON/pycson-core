"""Offline bridge test. Takes original journal316.py module path(s) as arguments."""
import hashlib,sys,http.client,subprocess,json,tempfile
from pathlib import Path
from unittest.mock import patch
from test_one import engine,main,T,materials
from resume import journal
import paired,follow

def check_writer(module,post,chain=False):
    lib=journal(module)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp);path=folder/lib.DB
        with patch.object(lib.time,'time',return_value=(T-134000)/1000) as clock:
            def feed(t,ask):
                payload=dict(started=(t-2000)/1000,ended=t/1000,rows=materials(),coverage={},calls=2,
                            orders=[],book={},known={},truncated={})
                clock.return_value=(t+400)/1000
                writer.batch([dict(kind='asks' if ask else 'bids',ts=t/1000,data=payload)])
            def traffic(a,b):
                clock.return_value=(b+100)/1000
                writer.batch([dict(kind='traffic',ts=t/1000,seen=1,invalid=0) for t in range(a,b,5000)])
            writer=lib.Journal(folder,True,60)
            feed(T-115000,True);feed(T-91000,False)
            writer.close()
            t=[T-63000];clock.return_value=t[0]/1000
            writer=lib.Journal(folder,True,60)
            def advance(delta):
                if t[0]==T-63000:
                    feed(T-58813,True);feed(T-35000,False);traffic(T-62000,T-30000)
                    t[0]=T-29000
                elif t[0]==T-29000:
                    traffic(T-27000,T);feed(T,True);t[0]=T+420
                elif t[0]==T+12500:
                    feed(T+30000,False);traffic(T+3000,T+35000)
                    t[0]=T+37000
                else:raise AssertionError(t)
            try:
                one=follow.Series(path,folder/'Reports',lambda:t[0],advance,lambda:t[0]/1000)
                with main.Local(one) as s:
                    def local(op,payload):
                        c=http.client.HTTPConnection(*s.server_address,timeout=5)
                        c.request('POST','/'+op,json.dumps(payload),headers={
                            'Origin':'chrome-extension://'+'a'*32,'Content-Type':'application/json','X-Pycson':s.token})
                        s.handle_request()
                        response=c.getresponse();r=json.loads(response.read());c.close()
                        assert response.status==200
                        return r
                    assert local('arm',{'follow':True} if chain else {})==dict(ok=True,end=T) and one.pin.seq==5
                    t[0]=post['first']['record']['stop']+50
                    assert local('first',post['first'])==dict(ok=True,again=True,after=post['first']['record']['stop']+2000)
                    t[0]=T+12500
                    r=local('finish',post['second'])
                    assert r==dict(ok=True,matched=True,more=True) if chain else r==dict(ok=True,matched=True)
                    if chain:
                        for n,rnd in enumerate(post['rechecks'],1):
                            at=T+n*60000
                            traffic(at-22000,at);feed(at,True);t[0]=at+560
                            assert local('next',{})==dict(ok=True,end=at,more=True,label='CD'[n-1])
                            feed(at+30000,False);traffic(at+3000,at+35000);t[0]=at+35500
                            result=local('observe',rnd)
                            assert result['more']==(n==1)
                        assert result['reason']=='D_observed'
                        assert s.done
                result=json.loads(one.output.read_bytes());view=result['exit_observation']
                assert view['same_visible_rows_by_product']==[True]*4 and not view['live_refresh_proven']
                assert view['original_fallbacks_seen_twice'] and result['material_count_possible']
                assert all(x['real_zero']==5 and x['expiry_null']==2 for x in view['first']['pages'])
                assert result['paired_windows']==1 and result['independent_followups']==0 and result['joint_observed_depth']
                assert view['segments'][0]['held']==[5]*4 and view['segments'][0]['fields_complete']==[0]*4
                assert view['segments'][0]['same_leader_on_all'] and view['segments'][0]['after_leader']==[4]*4
                assert view['first']['compatible_quantity_rules']==['num','unfilled','unfrozen']
                assert result['material_check']['persistent_by_family']==[6,6]
                assert result['material_check']['status']=='AB_clock_only'
                assert result['confirmed_furnaces']==0 and result['ev_usd'] is None and not result['execution_verified']
                assert not any(x in one.output.read_text(encoding='utf8') for x in ('uid_private_',post['first']['record']['pages'][0]['diagnostic']['rows'][0]['user']))
                assert len(list(one.out.iterdir()))==1
                assert 'expires_ms' not in one.output.read_text(encoding='utf8')
                for x in result['original_ten_check']['reads']:
                    assert 'trade_horizon' not in x
                    assert x['visible_depth']==[5]*4 and x['current_aligned']['depth']==[0]*4
                    assert x['current_aligned']['pressure'] is None
                if chain:
                    a=result['follow']
                    assert a['order_evidence']['bound_pages_per_read']==[4,4,4,4]
                    assert a['order_evidence']['distinct_orders']==20
                    assert a['supply_observation']['pages_by_read']==[4]*4
                    assert not a['supply_observation']['buyer_confirmed']
                    assert a['supply_observation']['pressure_stress_only'] is None
                    assert 'actions' not in json.dumps(result)
                    assert result['original_ten_check']['button_repeat']['bound_groups']==[5]*4
                    assert a['order_evidence']['order_bound_pressure_stress'] is None
                    assert '"cells"' not in json.dumps(result)
                    assert all(v['current_aligned']['depth']==[0]*4 for v in a['audit']['reads'])
                    assert not a['audit']['five_aligned_each_read']
                    print('PASS B1 B2 C D: visible 5, aligned 0, no inferred delivery or future sales')
                    assert a['exit_rechecks']==2 and a['primary_samples']==1 and not a['CD_verified']
                    assert len(a['steps'])==2 and all(step['postcheck']['reobserved_without_invalidation']==10 for step in a['steps'])
                    assert a['audit']['common_account_depth']==[5]*4
                    assert a['audit']['reads'][-1]['recurring_field_complete_depth']==[0]*4
                    print('PASS synthetic one start, 16 page visits, 4 reads, 3 consecutive material windows, 1 primary, rechecks 2, confirmed 0. SHA256 writer',hashlib.sha256(module.read_bytes()).hexdigest())
                    return
                print('PASS synthetic restarted collector, new A/B only, 12 retained, 8 pages, 1 bracket, 5 shared aliases, 0 strict, no EV. SHA256 writer',hashlib.sha256(module.read_bytes()).hexdigest())
            finally:writer.close()
if __name__=='__main__':
    assert len(sys.argv)>1
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'fake.json';q=Path(tmp)/'chain.json'
        subprocess.run(['node',str(Path(__file__).with_name('flows.js')),str(p),str(q)],check=True)
        for module in sys.argv[1:]:
            check_writer(Path(module).resolve(),json.loads(p.read_bytes()))
            check_writer(Path(module).resolve(),json.loads(q.read_bytes()),True)
