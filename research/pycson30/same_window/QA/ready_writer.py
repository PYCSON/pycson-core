"""Full synthetic chain using original writer, virtual panel and real local handler.
No transport outside a disposable local loopback test. All time is simulated.
"""
import io,sys,contextlib,json,hashlib,http.client,subprocess
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from test_one import T,materials,main
from resume import journal
import ready,calibration,source8,repeat8

def run(module,mode,driver=None):
    lib=journal(module)
    stream=journal(module.with_name('stream316.py'))
    cut=mode.startswith('cut_')
    ten_case=mode.startswith('source8_ten')
    repeat=mode.startswith('source8_pair')
    eight=mode.startswith('source8') or mode=='chain8'
    full=materials()[:10]
    initial=9 if mode.endswith('_nine') else 8
    for i,q in enumerate(full):
        q['id']=str(i+4000)
        if mode=='cut_prefix_costly':q['mills']=15000
        if not cut and i>=8:q['mills']=2730
    if mode.startswith(('source8_pair_pool','source8_pool')):
        initial=120
        full=[dict(full[0 if i%2==0 else 7],id=str(4000+i),
                   wear=(.4 if i%2==0 else .16)+i*.00001,mills=3000+i)
              for i in range(initial)]
    with TemporaryDirectory() as tmp,patch.object(lib.time,'time',return_value=(T-70000)/1000) as clock:
        home=Path(tmp)
        w=lib.Journal(home,True,60)
        now=[T-29000]
        def batch(t,events):
            clock.return_value=(T+t)/1000
            w.batch(events)
        def scan(t,asks=True):
            if cut and t==0 and mode=='cut_snapshot':
                full[9]['mills']=2730
            if cut and t==60000 and mode=='cut_rise_C':
                full[9]['mills']=3000
            if cut and t==120000 and mode=='cut_lost_D':
                full[9]['id']='5001'
            data=dict(started=(T+t-2000)/1000,ended=(T+t)/1000,calls=2,
               rows=full[:9] if t<=0 and mode=='cut_mix' else
                    full[:initial] if t<=0 and not cut else full,orders=[],coverage={},book={},known={},truncated={})
            batch(t+200,[dict(kind='asks' if asks else 'bids',ts=(T+t)/1000,data=data)])
        def traffic(start,end):
            batch(end,[dict(kind='traffic',seen=10,invalid=0,ts=(T+t)/1000) for t in range(start,end+1,5000)])
        def quotes(t,items,kind='new'):
            clock.return_value=(T+t)/1000
            batch(t+10,[stream._item(kind,dict(game='csgo',name=r['name'],item_id=r['id'],
                  delivery=r['delivery'],price=r['mills'],float=r['wear']),lib.NAMES) for r in items])
        def advance(delta):
            if now[0]==T-29000:
                traffic(-27000,-500);scan(0);now[0]=T+(3060 if eight else 260)
                return
            a=now[0]-T;now[0]+=round(1000*delta);b=now[0]-T
            if not eight and a<3000<=b:
                traffic(2900,2900)
                if not cut:
                    quotes(3000,full[8:9] if mode=='short' else full[8:])
                elif mode=='cut_relist':
                    quotes(2990,full[9:],'removed')
                    quotes(3000,[dict(full[9],id='6001',mills=2730)])
                elif mode=='cut_bounce':
                    quotes(2990,[dict(full[9],mills=3300)],'update')
                    quotes(3000,full[9:],'update')
                else:
                    count={'cut_two':2,'cut_three':3,'cut_mix':2}.get(mode,1)
                    for r in full[-count:]:
                        r['mills']=r['mills']-1 if mode.startswith('cut_prefix_') else 2730
                    quotes(3000,full[8:9] if mode=='cut_mix' else full[-count:],'update')
                    if mode=='cut_mix':quotes(3001,full[9:])
            for t in (() if mode in ('source8_pair_pending','source8_pair_timeout') else (7500,12500,17500)):
                if a<t<=b:
                    if mode=='source8_pending':continue
                    if t==12500 and mode=='source8_late':
                        quotes(4300,full[:1],'removed')
                        quotes(4500,[dict(full[0],id='8000')])
                    if t==12500 and mode=='source8_after':quotes(9000,full[:1],'removed')
                    traffic(t,t)
        try:
            scan(-58813);scan(-35000,False);traffic(-62000,-29000)
            s=(driver or (repeat8.Observed if repeat or ten_case else source8.Observed if eight else calibration.Observed if cut else ready.Gated))(home/lib.DB,home/'Reports',lambda:now[0],advance,lambda:now[0]/1000)
            ops=[]
            with main.Local(s) as server,subprocess.Popen(['node',str(Path(__file__).with_name('panel_ready.cjs')),mode],
                    text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,encoding='utf8') as js:
                try:
                    for line in js.stdout:
                        msg=json.loads(line);op=msg['op']
                        if op=='done':break
                        ops.append(op)
                        now[0]=msg['clock']
                        if op=='/first' and 'preview' not in msg['body']:
                            if mode=='cut_recover':
                                quotes(4000,[dict(full[9],mills=3000)],'update')
                                quotes(4100,full[9:],'update')
                            if mode=='cut_later':
                                full[9]['mills']=2100
                                quotes(4000,full[9:],'update')
                            if mode=='withdraw':
                                quotes(4000,[full[9]],'removed')
                                quotes(4100,[dict(full[9],id='6010',mills=500)])
                            if ten_case:
                                at={'early':3000,'tie':3460,'last':7500,'two':5500,'late':8041}.get(mode.split('_')[-1],4300)
                                if at<=8040:quotes(at,full[initial:])
                                if mode=='source8_ten_requote':
                                    quotes(6800,[dict(full[9],mills=2600)],'update')
                                if mode=='source8_ten_rise':
                                    quotes(5000,[dict(full[0],mills=9900)],'update')
                                    quotes(5300,full[:1],'update')
                            traffic(3100,now[0]-T)
                            if mode in ('source8_rise','source8_pair_rise'):
                                quotes(4300,[dict(full[0],mills=3100)],'update')
                                quotes(4500,full[:1],'update')
                            if mode=='source8_cut':
                                quotes(4300,[dict(full[0],mills=2800)],'update')
                            if eight and mode!='source8_gap':traffic(6500,6500)
                        if mode=='gap8_slow_lost' and op=='/finish':
                            quotes(18700,full[:1],'removed')
                        if mode=='bridge_base_lost' and op=='/finish':
                            quotes(12200,full[:1],'removed')
                            quotes(12400,[dict(full[0],id='8901')])
                        if repeat and op=='/finish':
                            if mode!='source8_pair_gap':traffic(11000,11000)
                            if mode=='source8_pair_pool_spare':quotes(12200,full[-1:],'removed')
                            if mode=='source8_pair_pool_bounce':
                                quotes(12200,[dict(full[0],mills=3900)],'update')
                                quotes(12400,full[:1],'update')
                            if mode in ('source8_pair_lost','source8_pair_lost_nine','source8_pair_pool_lost'):
                                quotes(12200,full[:1],'removed')
                                quotes(12250,[dict(full[0],id='8000')])
                            if mode in ('source8_pair_later','source8_pair_edge'):
                                quotes(msg['body']['record']['stop']-T+int(mode.endswith('_later')),full[:1],'removed')
                            if mode=='source8_pair_gap':traffic(15500,15500)
                            if mode=='source8_pair_pending':batch(16900,[])
                            elif mode!='source8_pair_timeout':traffic(16500,16500)
                            now[0]=T+17000
                        elif op in ('/finish','/observe'):
                            t=0 if op=='/finish' else (msg['pages']//4-2)*60000
                            if mode=='source8_ten_late':quotes(8041,full[initial:])
                            if mode=='source8_ten_lost':
                                quotes(12100,full[-1:],'removed')
                                quotes(12400,[dict(full[-1],id='9001')])
                            if mode=='source8_ten_bounce':
                                quotes(12300,[dict(full[-1],mills=9900)],'update')
                                quotes(12600,full[-1:],'update')
                            traffic(t+(11000 if ten_case else 3000),t+27500);scan(t+30000,False);traffic(t+31000,t+35000)
                            now[0]=T+t+36000
                        if op=='/next':
                            t=(msg['pages']//4-1)*60000
                            traffic(t-22000,t-500);scan(t);now[0]=T+t+(400 if mode=='early' else 3100)
                        c=http.client.HTTPConnection(*server.server_address,timeout=8)
                        c.request('POST',op,json.dumps(msg['body']),headers={'Origin':'chrome-extension://'+'a'*32,
                            'Content-Type':'application/json','X-Pycson':server.token})
                        server.handle_request()
                        response=c.getresponse()
                        assert response.status==200,(op,response.status,now[0]-T)
                        out=json.loads(response.read());c.close()
                        js.stdin.write(json.dumps(dict(clock=now[0],result=out))+'\n');js.stdin.flush()
                    assert js.wait(timeout=5)==0 and msg['op']=='done'
                finally:
                    if js.poll() is None:js.kill()
            if driver:main.finalize(s)
            elif eight:s.flush_source()
            result=json.loads(s.output.read_bytes())
            assert server.done and not result['confirmed_furnaces'] and result['ev_usd'] is None
            if eight or driver:
                return result,msg['pages'],ops
            q=result['gate']['before_pages']
            if cut:
                assert w.db.execute('pragma quick_check').fetchone()==('ok',)
                assert not result['execution_verified']
                f=result.get('follow',{})
                assert all(v.get('postcheck',{}).get('substitutions',0)==0 for v in f.get('steps',[]))
                return result,msg['pages']
            if mode=='short':
                assert ops==['/arm'] and msg['pages']==0 and q['status']=='no_fit_in_time'
            elif mode=='withdraw':
                assert ops==['/arm','/first'] and msg['pages']==4 and result['stop_reason']=='first_lost'
                assert q['at_first']['not_invalidated']==9
            elif mode=='early':
                assert msg['pages']==12 and result['follow']['stop_reason']=='C_aligned_depth'
                assert not result['follow']['field_chain_stage']
            else:
                assert msg['pages']==16 and ops==['/arm','/first','/finish','/next','/observe','/next','/observe'],(msg,ops,q,result.get("stop_reason"),result.get("follow",{}).get("stop_reason"))
                assert result['first_decision']['pressure_example']['support_plan']=='8+2'
                assert result['follow']['stop_reason']=='D_observed' and result['paired_windows']==1
                if mode in ('event','eventWide'):
                    f=result['follow']
                    assert not f['field_chain_stage']
                    assert not f['confirmed_furnaces']
                    assert not f['execution_verified']
                    assert 'book_events' in f and '"rp"' not in json.dumps(result)
                    rows=f['book_events']['cuts']
                    assert len(rows)==3
                    assert rows[-1]['page_rows'][2]['down']==1
                    if mode=='event':
                        assert rows[0]['page_rows'][0]=={'not_before_response':6}
                        assert all(x['new_or_price']['depth'][0]==0 for x in rows)
                        assert all(x['new_or_price']['conditional'] is None for x in rows)
                    else:
                        assert rows[-1]['new_or_price']['seats']==20
                        assert not rows[-1]['new_only']['conditional']['pressure_line']
                        assert rows[-1]['new_or_price']['conditional']['pressure_line_stress']
                else:
                    assert result['follow']['field_chain_stage']
                assert all(v['postcheck']['substitutions']==0 for v in result['follow']['steps'])
                delta=3000 if mode=='eventWide' else 0
                assert q['through_second']==10 and q['slack_ms']==12980-delta,q
                assert q['first_request_after_last_quote_ms']==460+delta
                assert all(l.key not in s.output.read_text(encoding='utf8') for l in s.locked)
            assert w.db.execute('pragma quick_check').fetchone()==('ok',)
            return msg['pages']
        finally:w.close()

if __name__=='__main__':
    for name in sys.argv[1:]:
        path=Path(name).resolve()
        with contextlib.redirect_stdout(io.StringIO()):
            counts=[run(path,k) for k in ('short','withdraw','early','normal')]
        print('PASS synthetic JS panel to local HTTP and original writer. Pages if short, withdrawn, early C, normal',counts,
            'Normal B 17020 ms, C/D both passed, 0 replacements, 0 live reads. Writer SHA256',hashlib.sha256(path.read_bytes()).hexdigest())
