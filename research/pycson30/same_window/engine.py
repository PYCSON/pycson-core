"""Single local admission decision followed by one time-aligned four-page read."""
import json,time
import cue,exposure as e,join as j,verify as v
from fractions import Fraction as F


def candidate(rows):
    # No old exit prices. A/B retained distinct physical buckets only. Up to two
    # unknown additional positions get the full physical range; never quote them.
    lo,hi=e.b.bounds(e.PR)
    cols=[[r for r in rows if r[0]==g and r[3]] for g in (0,1)]
    prices=[sorted(r[2] for r in c) for c in cols]
    wear=[sorted(r[1] for r in c) for c in cols]
    tests=[]
    for k in (8,9):
        for a in range(k+1):
            b=k-a
            if a>len(wear[0]) or b>len(wear[1]):continue
            mn=sum(wear[0][:a])+sum(wear[1][:b])
            mx=sum(wear[0][len(wear[0])-a:])+sum(wear[1][len(wear[1])-b:])+10-k
            if mn>=hi*10 or mx<lo*10:continue
            cost=sum(prices[0][:a])+sum(prices[1][:b])
            tests.append(dict(base=k,gallery_base=a,cs20_base=b,face_floor_mills=cost,
                needed_weighted_fourth_usd=round(float((F(cost,1000)*F('1.039')+F('.35'))*v.CARRY*F('1.01')),6)))
    return dict(retained=list(map(len,cols)),possible_supports=tests,
                status='request_depth' if tests else 'insufficient_retention_or_wear')

def preflight(db,pin):
    frames,tag=cue.material_hash(db,pin.seq)
    v.check(tag==pin.key)
    a,b=(j.read_frame('asks',r[5],r[6]) for r in (frames[0],frames[2]))
    names=dict(db.execute('select n,name from instrument'))
    v.check(all(r[0] in names for bucket in (a,b) for r in bucket.values()))
    ev=db.execute('SELECT ms,lower(hex(item)),n,kind,mills,wear,delivery,paint FROM tape WHERE sid=? AND ms BETWEEN ? AND ? ORDER BY ms,seq LIMIT 5001',
                  (pin.sid,frames[0][2],pin.end)).fetchall()
    v.check(len(ev)<=5000)
    rows=j.pool(names,a,b,ev,frames[0][3],pin.end,pin.end,pin.end)
    return candidate(rows)

def summaries(body,view):
    f=body['profiles']; n=view['rows']
    keys={'count','exact','typed','different','unknown','keys','nested','split_keys','shared_nested','consistent_across_titles'}
    v.check(type(f)is dict and set(f)==keys and all(type(t)is int and 0<=t<=n for t in f.values()))
    v.check(f['count']==n and sum(f[k] for k in ('exact','typed','different','unknown'))==n)
    v.check(f['exact']==view['all_rows_by_fields']['profile_linked'] and
            f['typed']+f['different']<=view['profile_mismatch'])
    v.check(f['keys']<=view['distinct_raw_ids'] and f['consistent_across_titles']<=f['keys'])
    status=body['rendered']
    v.check(type(status)is list and len(status)==4)
    possible={'num','real','unfilled','unfrozen'}
    observed=0
    for page,d in zip(body['record']['pages'],status,strict=True):
        v.check(type(d)is dict and d.get('status') in ('not_read','price_mismatch','price_multiset'))
        if d['status']!='price_multiset':
            v.check(len(d)==1);continue
        count=page['stats']['rows']
        v.check(set(d)=={'status','num','real','unfilled','unfrozen','ambiguous','unique','positive'})
        v.check(all(type(val)is int and 0<=val<=count for k,val in d.items() if k!='status'))
        v.check(d['ambiguous']+d['unique']==count and count>0)
        possible={k for k in possible if d[k]==count}
        observed+=1
    return dict(profile_map=f,rendered=status,pages_price_aligned=observed,
        compatible_quantity_rules=sorted(possible) if observed else [],
        verified_remaining=False,verified_independent_buyers=False)

class One:
    def __init__(self,path,out,clock=cue.millis,sleep=time.sleep,mono=time.monotonic):
        self.path=path;self.out=out;self.clock=clock;self.sleep=sleep;self.mono=mono
        self.state='idle';self.gate=None;self.pin=None;self.output=None
    def now(self):
        t=self.clock()
        cue.clock_ok(self.wall,self.tick,t,self.mono())
        return t
    def arm(self):
        v.check(self.state=='idle')
        self.state='waiting';self.wall=self.clock();self.tick=self.mono()
        # After an interruption, wait for the first fresh A in the current
        # collecting session. No joining to the previous session and no second click.
        sid=None
        while True:
            with cue.read(self.path) as db:
                anchor=cue.arm(db,self.now())
                if sid is not None and sid!=anchor[1]:raise cue.Stop('采集已重启，未沿用旧窗口。')
                sid=anchor[1]
                if db.execute("select 1 from scan where sid=? and kind='asks' limit 1",(sid,)).fetchone():break
            if self.now()-self.wall>85000:raise cue.Stop('重启后尚未读到首轮挂牌。')
            self.sleep(.35)
        print('等待下一次新挂牌，最长 85 秒。',flush=True)
        while True:
            with cue.read(self.path) as db:
                pin=cue.next_pin(db,anchor,self.now())
                if pin:
                    self.pin=pin
                    self.gate=preflight(db,pin)
                    break
            self.sleep(.20)
        if self.now()-pin.end>5000:raise cue.Stop('提示延迟过大。')
        if self.gate['status']!='request_depth':
            self.state='skipped'
            self.record('skip',dict(material_end=pin.end,gate=self.gate,exit_pages=0))
            return dict(ok=True,skip=True)
        self.state='armed'
        print('首个新窗口已固定，正在等待四个页面。',flush=True)
        return dict(ok=True,end=pin.end)
    def record(self,kind,data):
        if hasattr(self,'pool'):
            import qtycheck
            qtycheck.attach(self,data)
        # Run after selection and all available rechecks, even on a B1 rejection.
        if kind=='result' and hasattr(self,'first_report'):
            report=self.first_report()
            if report is not None:data['first_birth']=report
        if kind=='result' and hasattr(self,'second_report'):
            report=self.second_report()
            if report is not None:data['second_birth']=report
        if kind=='result' and hasattr(self,'left') and 'exit_observation' in data:
            import ReviewReports
            data['first_counters']=ReviewReports.enrich(self.left)
        data.update(confirmed_furnaces=0,execution_verified=False,ev_usd=None)
        data['market_basis']=dict(input='waxpeer_ask_usd',output='buff_bid_cny',
            purpose='current_quote_pressure_only',steam_wallet_included=False,
            retention='same_listing_seen_not_inventory', price_lock='analysis_only',
            delivery='not_observed', reversal='not_observed', trade_up_ready_at=None,
            output_transferable_at=None, output_marketable_at=None, settlement=None,
            future_prices=None, requires_same_bid_until_unlock=False,
            cash_fees_verified=False, carrying_days_scenario=14)
        raw=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
        key=('scan_'+str(self.pin.end)) if kind=='skip' else data['exit_observation']['window_key'][:16]
        self.out.mkdir(parents=True,exist_ok=True)
        dst=self.out/('one_'+key+'.json')
        try:
            with dst.open('xb') as f:f.write(raw)
        except FileExistsError:
            v.check(dst.is_file() and dst.stat().st_size==len(raw) and dst.read_bytes()==raw)
        self.output=dst
    def finish(self,body):
        v.check(self.state=='armed')
        self.state='checking'
        record=body['record']
        v.check(set(body)=={'record','profiles','rendered'})
        v.check(record['start']==self.pin.end and record['stop']<=self.pin.end+30000)
        v.check([p['goods']for p in record['pages']]==e.G)
        ordered=[p['stamp'] for p in record['pages']]
        v.check(all(a[1]<b[0]for a,b in zip(ordered,ordered[1:])) and ordered[-1][1]<=self.now()+300)
        view=e.analyze_body(json.dumps(record,allow_nan=False,separators=(',',':')).encode())
        cue.validate(view,self.pin)
        info=summaries(body,view)
        print('已收到四页，核对资料、数量与原材料时钟。',flush=True)
        while True:
            with cue.read(self.path) as db:result=cue.finish(db,self.pin,view,self.now())
            if result:break
            self.sleep(.75)
        result.update(gate=self.gate,diagnostics=info,format='pycson.one_window.1',
            fee_scenario_only=True,fee_parameters=dict(CNY_per_USD=str(float(v.FX)),
            sale_fraction='0.015',withdraw_fraction='0.01',cash_haircuts=['0.01','0.01'],
            fixed_usd='1',buy_multiplier='1.039',buy_fixed_usd='.35',annual_carry='.05',
            days=14,cost_stress='1.01'))
        self.record('result',result)
        self.state='finished'
        return dict(ok=True,matched=result['material_check']['status']=='AB_clock_only')

def present(data):
    g=data['gate']
    if data.get('exit_pages')==0:return '留存底料不足或磨损不相容，未打开商品页。'
    v=data['exit_observation'];m=data['material_check'];d=data['diagnostics']
    msg=['收到四页，时长 %.3f 秒。'%(v['span_ms']/1000),
        '界面价格对齐 %s 页。资料映射冲突 %s / %s。'%(d['pages_price_aligned'],d['profile_map']['split_keys'],d['profile_map']['shared_nested'])]
    if m['status']!='AB_clock_only':msg.append('未通过时钟与连续性检查。')
    elif not any(s['status']=='visible_quotes_scenario_only' for s in v['segments']):msg.append('没有可用于成本排除的完整退出阶梯。')
    elif not m.get('screen'):msg.append('本轮可见报价未给出可用成本上界。')
    elif m.get('unresolved'):msg.append('有组合尚未被成本下界排除。')
    else:msg.append('已检查的当前池组合均超界或缺料。')
    msg.append('未确认真实余量、买家独立性或整炉成交。')
    return '\n'.join(msg)
