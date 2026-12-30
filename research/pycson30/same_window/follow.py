"""Finite opt-in B/C/D observation. Only the original B selection can advance."""
from collections import Counter
import struct
import eventproof, unitspan, jointdeadline, later, birthwindow, exitproof, counterflow, cue, join, paired, ten, countproof, accountcheck, orderchange, retained
from verify import check, number


def recheck(db, pins, cut, last, locked, evidence=None):
    """Repeat *all* prior pins and post-cut events. A gap never becomes a sale.
    A late event cannot quietly rescue a re-listed ID. Never reprice downward.
    """
    initial=pins[0]
    check(len(locked)==len({r.key for r in locked})==len({r.bucket for r in locked})==10)
    check(2<=len(pins)<=3 and initial.end<=cut<pins[-1].end<=last<=pins[-1].end+30000)
    source={r.key:r for r in locked}
    rows,_=ten.material(db,initial,cut,supplements=any(r.gated for r in locked))
    before={r.key:r for r in rows}
    why={k:'late_correction' for k,r in source.items() if before.get(k)!=r}
    names=dict(db.execute('select n,name from instrument'))
    paint={k:r.paint for k,r in source.items()}
    seed={k:r.seed for k,r in source.items()}
    def changed(tags,k,val):
        if val is None:return False
        if tags[k] is None:tags[k]=val
        return tags[k]!=val
    for i,pin in enumerate(pins[1:],1):
        check(pin.sid==initial.sid and pin.seq==initial.seq+2*i)
        frames,h=cue.material_hash(db,pin.seq)
        check(h==pin.key and frames[-1][3]==pin.end and frames[-1][1]==pin.sid)
        asks=join.read_frame('asks',*frames[-1][5:7])
        for k,r in source.items():
            if k in why:continue
            item=asks.get(k)
            if item is None:why[k]='not_reobserved'
            elif item[0]!=r.n or item[6] not in join.TRADE:why[k]='item_or_delivery'
            elif item[2]>r.cost:why[k]='price_rose'
            elif join.shape(item,names)!=(r.family,r.wear,*r.bucket):why[k]='wear_or_title'
            elif changed(paint,k,item[4]) or changed(seed,k,item[5]):why[k]='paint_or_seed'
            elif ((paint[k] is not None and item[4] is None) or
                  (seed[k] is not None and item[5] is None)):why[k]='identity_incomplete'
    # Include the full path, even rises and withdrawals between two equal books.
    events=db.execute('SELECT ms,lower(hex(item)),n,kind,mills,wear,delivery,paint,seq FROM tape '
        'WHERE sid=? AND ms>? AND ms<=? ORDER BY ms,seq LIMIT 20001',(initial.sid,cut,last)).fetchall()
    if len(events)>20000:raise cue.Stop('事件过多，未核实原十件。')
    for t,k,n,kind,cost,wear,delivery,code,seq in events:
        if k in why or k not in source:continue
        r=source[k]
        if kind!='update':why[k]='withdrawn_or_relisted'
        elif n!=r.n or not number(cost) or delivery not in join.TRADE:why[k]='item_or_delivery'
        elif cost>r.cost:why[k]='price_rose'
        elif wear is not None and struct.pack('f',wear)!=r.bucket[1]:why[k]='wear_or_title'
        elif changed(paint,k,code):why[k]='paint_or_seed'
    times=[initial.end]
    for t,k,val in db.execute('select ms,kind,value from health where sid=? and ms between ? and ? order by ms',
                             (initial.sid,initial.end,last)):
        if k in join.BAD or k=='traffic' and not val:raise cue.Stop('期间采集有中断。')
        if k=='traffic':times.append(t)
    times.append(last)
    if max(y-x for x,y in zip(times,times[1:]))>8000:raise cue.Stop('原十件跟踪期间有断流。')
    if evidence is not None and not why:
        evidence['events']=retained.freeze(events,source,pins[-1].end)
    return dict(reobserved_without_invalidation=10-len(why),causes=dict(Counter(why.values())),
                through_ms=last,substitutions=0,locked_face_mills=sum(r.cost for r in locked))


def clock_span(db,pin,last):
    frames,tag=cue.material_hash(db,pin.seq)
    check(tag==pin.key and frames[-1][3]==pin.end and pin.end<=last)
    start=frames[-1][2]
    return dict(scan_start_ms=start,scan_end_ms=pin.end,last_response_ms=last,
                since_scan_end_ms=last-pin.end,from_earliest_ms=last-start,
                conservative_30s=last-start<=30000)


def differences(before,after):
    # Ignore order of rows and timestamps. Changed aliases alone are not a changed quote.
    def quotes(page):
        return Counter((r['fen'],m['shown']) for r,m in paired.by_order(page))
    def ids(page):
        return Counter((r['user'],m['profile'],r['oid']) for r,m in paired.by_order(page))
    pages=list(zip(before['pages'],after['pages'],strict=True))
    return dict(price_or_quantity_changed=[quotes(p)!=quotes(q) for p,q in pages],
                account_or_order_changed=[ids(p)!=ids(q) for p,q in pages])


def measured(rounds,locked):
    """Post-check at the fixed wear only. No later bid can enter earlier books."""
    bad=paired.conflicts(*rounds)
    links=paired.identity.Links(rounds)
    owners={}
    for rnd in rounds:
        for page in rnd['pages']:
            for row,_ in paired.by_order(page):
                if not row['oid']:continue
                signature=(page['goods'],row['user'])
                if owners.setdefault(row['oid'],signature)!=signature:
                    raise cue.Stop('同一订单对应不同商品或账号。')
    x=sum(r.wear for r in locked)/10
    g=sum(r.family==0 for r in locked)
    cost=sum(r.cost for r in locked)
    groups=[next(b for lo,hi,b in paired.freeze(rnd,bad) if lo<=x<hi) for rnd in rounds]
    aliases=[[{(r['user'],m['profile']) for r,m in page} for page in b] for b in groups]
    sets=[set.intersection(*ss) for ss in zip(*aliases)]
    # One-order quantities never multiply buyers. Stable accounts need not
    # retain the same order ID. Overlap is reported separately from each read.
    def summarize(b):
        val=ten.rate(b,g,cost)
        return dict(depth=list(map(len,b)),after_removal_234_fen=[[r['fen'] for r,m in p[2:5]] for p in b],
                    pressure=val[0] if val else None)
    views=[]
    for i,b in enumerate(groups):
        stable=[[(r,m) for r,m in p if (r['user'],m['profile']) in s] for p,s in zip(b,sets)]
        fields,plain=paired.current_fields(rounds[i],bad,x,g,cost,links)
        eligible=[[(r,m) for r,m in p if (r['user'],m['profile']) in s] for p,s in zip(plain,sets)]
        overlap=[len(a&z) for a,z in zip(aliases[i-1],aliases[i])] if i else None
        views.append(dict(current_aligned=fields,label=('B1','B2','C','D')[i],**summarize(b),
            also_previous_read=overlap,recurring_accounts=summarize(stable),
            recurring_field_complete_depth=list(map(len,eligible)),
            displayed_total=[sum(m['shown'] for r,m in p) for p in b],
            wear_restricted=[sum(r['cond'][0]=='wear' for r,m in p) for p in b],
            fee_field=[dict(Counter(m['fee'] for r,m in p)) for p in b]))
    def meet(rows,field):
        return all(row['pressure'] and row['pressure'][field] for row in rows)
    stable=[row['recurring_accounts'] for row in views]
    identity=[r['current_aligned']['identity'] for r in views]
    merged=[i['aligned'] for i in identity]
    return dict(identity_mapping=links.stats,shop_coverage_all=all(i['shop_coverage_complete'] for i in identity),
        five_merged_all=all(min(i['depth'])>=5 for i in merged),
        merged_stage_all=meet(merged,'pressure_stage'),
        merged_stress_all=meet(merged,'pressure_line_stress'),
        merged_both_stress_all=meet([i['both'] for i in identity],'pressure_line_stress'),
        reads=views,excluded_conflicts=len(bad),common_account_depth=list(map(len,sets)),
        five_recurring_per_product=min(map(len,sets))>=5,
        stage_all=meet(views,'pressure_stage'),stress_line_all=meet(views,'pressure_line_stress'),
        recurring_stress_line_all=meet(stable,'pressure_line_stress'),
        five_aligned_each_read=all(min(v['current_aligned']['depth'])>=5 for v in views),
        aligned_stage_all=meet([v['current_aligned'] for v in views],'pressure_stage'),
        aligned_stress_line_all=meet([v['current_aligned'] for v in views],'pressure_line_stress'),
        both_count_models_stress_all=meet([v['current_aligned']['both_count_models'] for v in views],
                                         'pressure_line_stress'),
        every_read_has_five=all(min(row['depth'])>=5 for row in views),
        balance_verified=False,independent_buyers_verified=False,actual_fees_verified=False,
        transitions=[differences(a,z) for a,z in zip(rounds,rounds[1:])],
        unchanged_pairs=[all(p['diagnostic']['rows']==q['diagnostic']['rows'] and p['paired']==q['paired']
           for p,q in zip(a['pages'],z['pages'])) for a,z in zip(rounds,rounds[1:])])


class Series(paired.Pair):
    follow=False
    pending=None
    def rejection(self,label,audit):
        if self.use_fields:
            if not audit['five_aligned_each_read']:return label+'_aligned_depth'
            if not self.ten['stage_or_better'] or not audit['aligned_stage_all']:return label+'_aligned_stage'
            if not audit['five_merged_all']:return label+'_identity_depth'
            if not audit['merged_stage_all']:return label+'_identity_stage'
        else:
            if not audit['every_read_has_five']:return label+'_depth'
            if not self.ten['stage_or_better'] or not audit['stage_all']:return label+'_below_stage'
        return None

    def remember(self,label,audit):
        # Freeze contemporaneous decisions. Discovering more links may invalidate
        # an old ladder but can never erase a past failure of the controls.
        cuts=self.chain.setdefault('identity_cuts',[])
        rows=audit['reads']
        last=rows[-1]['current_aligned']['identity']['both']
        cuts.append(dict(through=label,latest_depth=last['depth'],
            latest_stress_234=last['pressure']['pressure_stress_234_usd'] if last['pressure'] else None,
            coverage=audit['shop_coverage_all'],
            stress=all(audit[k] for k in ('aligned_stress_line_all','both_count_models_stress_all',
                                           'merged_stress_all','merged_both_stress_all'))))

    def record(self,kind,data):
        if not self.follow or 'original_ten_check' not in data:
            return super().record(kind,data)
        self.pending=data
        self.pins=[self.pin]
        self.rounds=[self.left,self.right]
        self.chain=data['follow']=dict(basis=self.basis,steps=[],exit_rechecks=0,primary_samples=int(bool(data['paired_windows'])),
            fresh_server_book_proven=False,CD_verified=False,confirmed_furnaces=0)
        self.reason='B_time_or_material'
        if not data['material_count_possible']:return
        with cue.read(self.path) as db:
            self.chain['B_clock']=clock_span(db,self.pin,self.right['stamps'][-1][1])
        self.chain['audit']=audit=measured(self.rounds,self.locked)
        if not self.chain['B_clock']['conservative_30s']:
            self.pending['display_changes']=dict(status='timing_unverified',remaining_verified=False)
            self.reason='B_span_uncertain'
            return
        accountcheck.append(self.chain,self.rounds,self.locked,paired)
        if self.use_fields:
            plan=self.ten['pressure_example']
            first=paired.current_fields(self.left,paired.conflicts(self.left),
                  sum(r.wear for r in self.locked)/10,plan['gallery'],plan['face_mills'],
                  paired.identity.Links([self.left]))[0]
            one=first['identity']
            both=one['both']
            self.chain['identity_cuts']=[dict(through='B1',latest_depth=both['depth'],
                latest_stress_234=both['pressure']['pressure_stress_234_usd'] if both['pressure'] else None,
                coverage=one['shop_coverage_complete'],
                stress=all(bool(z['pressure'] and z['pressure']['pressure_line_stress'])
                           for z in (first,first['both_count_models'],one['aligned'],both)))]
            self.remember('B2',audit)
        self.reason=self.rejection('B',audit)

    def end(self,reason):
        self.state='finished'
        if self.pending is not None:
            qualified=bool(reason=='D_observed' and self.use_fields and self.chain['exit_rechecks']==2
                and self.chain['audit']['aligned_stage_all'])
            self.chain.update(field_chain_stage=qualified,
                field_chain_stress=qualified and self.chain['audit']['aligned_stress_line_all'],
                both_count_models_chain_stress=qualified and self.chain['audit']['aligned_stress_line_all']
                    and self.chain['audit']['both_count_models_stress_all'],
                stop_reason=reason,observation_complete=reason=='D_observed',
                              execution_verified=False)
            cuts=self.chain.get('identity_cuts',[])
            complete=qualified and len(cuts)==4
            self.chain['identity_observed_stress']=bool(complete and all(c['stress'] for c in cuts))
            self.chain['identity_chain_stress']=(self.chain['identity_observed_stress']
                if complete and all(c['coverage'] for c in cuts) else None)
            clocks=[r['audit']['order_clock']['status'] for r in self.rounds]
            self.chain['time_checks']=clocks
            self.chain['timed_identity_stress']=(self.chain['identity_chain_stress']
                if clocks==['bounded']*4 else None)
            if any('order_screen' in r['audit'] for r in self.rounds):
                self.chain['order_evidence']=paired.screenproof.chain(self.rounds,self.chain)
            if self.left.get('supply_mode'):
                self.chain['supply_observation']=dict(
                    pages_by_read=[sum(r['audit'].get('supply_pages',[])) for r in self.rounds],
                    aligned_depth=[r['current_aligned']['identity']['aligned']['depth']
                                   for r in self.chain.get('audit',{}).get('reads',[])],
                    pressure_stress_only=(bool(self.chain['field_chain_stress'] and
                        self.chain['audit']['merged_stress_all'])
                        if complete and clocks==['bounded']*4 and self.chain['audit']['shop_coverage_all']
                        and all(all(r['audit'].get('supply_pages',[False])) for r in self.rounds) else None),
                    remaining_verified=False,buyer_confirmed=False,execution_verified=False)
            trace=self.chain.get('account_trace')
            if trace and trace['cuts']:
                self.chain['order_updates']=orderchange.close(trace['cuts'])
                self.chain['retained_window']=retained.summarize(self.rounds,trace['cuts'])
                self.chain['counter_flow']=counterflow.summarize(self.rounds,trace['cuts'],self.chain['retained_window'])
                self.chain['material_activity']=birthwindow.summarize(self.rounds,self.locked,self.chain)
                self.chain['conditional_exit']=exitproof.close(self.rounds,self.locked,self.chain)
                if hasattr(self,"pool"):
                    if self.use_fields:
                        import standing
                        standing.attach(self.chain,self.rounds,self.locked,paired)
                    self.chain["joint_deadline"]=jointdeadline.summarize(self.rounds,self.locked)
                    self.chain["unit_span"]=unitspan.measure(self.rounds,self.locked,paired)
                    if any(any(r.get('_fixed',())) for r in self.rounds):
                        self.chain['book_events']=eventproof.measure(self.rounds,self.locked,paired)
                    self.chain["later_order"]=later.summarize(self.rounds,self.locked,paired)
            super().record('result',self.pending)
            self.pending=None
        return dict(ok=True,more=False,reason=reason)

    def finish(self,body):
        response=super().finish(body)
        if not self.follow:return response
        if self.reason:return {**response,**self.end(self.reason)}
        self.state='waiting_next'
        return dict(**response,more=True)

    def _live(self,db):
        if cue.arm(db,self.now())[1]!=self.pin.sid:
            raise cue.Stop('采集会话变化，停止复核。')

    def next_window(self):
        check(self.state=='waiting_next' and len(self.pins) in (1,2))
        self.state='checking'
        prev=self.pins[-1]
        label='CD'[len(self.pins)-1]
        print('只等待紧邻的 '+label+' 轮原件，未通过前不打开商品页。',flush=True)
        anchor=(prev.seq,prev.sid,prev.end)
        while True:
            with cue.read(self.path) as db:
                self._live(db)
                pin=cue.next_pin(db,anchor,self.now())
                if pin:
                    check(pin.seq==prev.seq+2)
                    frame=cue.material_hash(db,pin.seq)[0][-1]
                    check(frame[2]>self.rounds[-1]['stop'])
                    self.pins.append(pin)
                    self._before_read={}
                    proof=recheck(db,self.pins,getattr(self,'origin',self.left['stop']),pin.end,self.locked,self._before_read)
                    break
            self.sleep(.25)
        step=dict(label=label,scan_end_ms=pin.end,precheck=proof)
        self.chain['steps'].append(step)
        if proof['reobserved_without_invalidation']!=10:
            return self.end(label+'_original_missing')
        if self.now()-frame[2]>=30000:return self.end(label+'_span_uncertain')
        if not 0<=self.now()-pin.end<=5000:return self.end(label+'_late')
        self.state='waiting_read'
        return dict(ok=True,more=True,end=pin.end,label=label)

    def observe(self,body):
        check(self.state=='waiting_read')
        self.state='checking'
        pin=self.pins[-1];step=self.chain['steps'][-1];label=step['label']
        rnd=paired.decode(body,pin,self.now())
        paired.screenproof.pin_mode(rnd,self.left)
        check(rnd['stop']>=rnd['stamps'][-1][1] and rnd['stamps'][0][0]>=pin.end)
        check(rnd['audit']['window_key'] not in {r['audit']['window_key'] for r in self.rounds})
        check(min(s[2] for s in rnd['stamps'])>max(s[2] for s in self.rounds[-1]['stamps']))
        lo,hi=paired.offset([s for r in self.rounds+[rnd] for s in r['stamps']])
        if lo>hi:return self.end(label+'_clock_conflict')
        view=paired.base_view(rnd)
        step.update(exit_audit=rnd['audit'],ms_after_scan=view['last_ms']-pin.end,offset_range_ms=[lo,hi])
        while True:
            with cue.read(self.path) as db:
                self._live(db)
                result=cue.finish(db,pin,view,self.now())
                if result:
                    step['batch_clock']=clock_span(db,pin,view['last_ms'])
                    if not step['batch_clock']['conservative_30s']:return self.end(label+'_span_uncertain')
                    step['clock']=result['material_check']['status']
                    if step['clock']!='AB_clock_only':return self.end(label+'_clock_lost')
                    after_read={}
                    step['postcheck']=proof=recheck(db,self.pins,getattr(self,'origin',self.left['stop']),view['last_ms'],self.locked,after_read)
                    break
            if self.now()-pin.end>85000:return self.end(label+'_late')
            self.sleep(.55)
        if proof['reobserved_without_invalidation']!=10:return self.end(label+'_original_lost')
        if self.left.get('supply_mode'):
            prev=self.rounds[-1]
            prior=prev.get('_retained',{}).get('selected',frozenset())
            rnd['_retained']=retained.prepare(self.locked,self.left['stop'],prev['stop'],
                pin.end,view['last_ms'],self._before_read['events'],after_read['events'],prior)
        self.rounds.append(rnd)
        audit=measured(self.rounds,self.locked)
        self.pending['display_changes']=countproof.series(self.rounds,paired.conflicts(*self.rounds))
        self.chain.update(audit=audit,exit_rechecks=len(self.rounds)-2)
        accountcheck.append(self.chain,self.rounds,self.locked,paired)
        if self.use_fields:self.remember(label,audit)
        why=self.rejection(label,audit)
        if why:return self.end(why)
        if label=='D':return self.end('D_observed')
        self.state='waiting_next'
        return dict(ok=True,more=True)

def present(data):
    import qtycheck,standing
    return _present(data)+qtycheck.present(data)+standing.present(data)

def _present(data):
    info=data.get('follow')
    if not info:
        import depthloss
        return paired.present(data)+depthloss.present(data)
    text=('首读按字段筛选。' if info.get('basis')=='aligned_now' else '首读字段不足，仅作可见价对照。')
    plan=data.get('first_decision',{}).get('pressure_example',{})
    if plan.get('repriced_count'):
        text+=f"原件降价占 {plan['repriced_count']} 个补料位，锁价较前次快照低 {plan['cut_saving_mills']/1000:.3f} 美元。"
    if 'supply_observation' in info:
        text+='按同页供应余量核对，未确认余额。'
    if info.get('account_trace',{}).get('cuts'):
        last=info['account_trace']['cuts'][-1]
        text+='持续出现的账号组数（同号 / 含稳定映射）'+str(last['equal_only_by_product'])+' / '+str(last['groups_by_product'])+'，仅作对照。'
        move=last['order_changes']
        if move['measured_pages']==4 and last['through']!='B2':
            text+=(last['through']+' 轮同时见到原单余量变化及窗内更新时间的页面有 '
                   +str(move['pages_with_bounded_change'])+'/4。直接同号前五组中，'
                   +str(move['direct_top5_with_change'])+' 席有本单变化证据，不能据此确认成交。')
    matched=info.get('retained_window',{}).get('same_orders_C_D')
    if matched:
        direct=matched['direct']
        text+=('两次均能定位变化的同号原单，按快照为 '+str(direct['snapshot']['total'])
               +' 席，计入原十件逐件报价后为 '+str(direct['ten_updates']['total'])+' 席。')
    flow=info.get('counter_flow',{})
    if flow.get('b2'):
        cap=flow['b2']['direct']['possible_two_R_rises_by_product']
        text+='原单保持正余量且 real_num 连续两次增加，同号前五组最多 '+str(sum(cap))+'/20 席。此上限只衡量信号，不能判断买家是否有效。'
        if flow['same_orders_C_D']:
            counts=flow['same_orders_C_D']['direct']['ten_updates']
            rises=sum(counts['original_two_R_rises_by_product'])
            text+=('同号原单两次均见 real_num 增加 '+str(rises)+' 席，出现回退 '
                   +str(counts['moves_with_R_decrease'])+' 席。均不证明成交。')
    proof=info.get('expiry_evidence',{}).get('same_furnace_C_D')
    if proof:
        need=proof['minimum_order_proofs_for_20']
        text+=('原炉同号组明确到期 '+str(proof['slots_with_explicit_expiry'])+'/20 席。'
               +('即使所有空到期都核实，仍缺 '+str(proof['still_short_if_all_null'])+' 席。'
                 if need is None else '凑齐五组至少还需核实 '+str(need)+' 笔订单的期限。')
               +'空值只作条件对照。')
    text+=exitproof.present(info.get('conditional_exit'))
    text+=birthwindow.present(info.get('material_activity'))
    text+=unitspan.present(info.get("unit_span"))
    text+=later.present(info.get("later_order"))
    text+='原件复核 '+str(info['exit_rechecks'])+'/2。'
    if 'audit' in info:
        end=info['audit']['reads'][-1]
        text+='最近完成的 '+end['label']+' 各页可见账号数 '+str(end['depth'])+'，其中按当前字段另筛后 '+str(end['current_aligned']['depth'])+'。'
        if info.get('identity_chain_stress') and info.get('timed_identity_stress') is None:
            text+='缺少服务器时差核对，时效结果未知。'
        if info.get('identity_chain_stress') is False:
            text+='归并及数量联合压力未过。'
        elif info.get('field_chain_stress') and info.get('identity_chain_stress') is None:
            text+='同源证据不足，归并结果未确认。'
        if info.get('field_chain_stress') and not info.get('both_count_models_chain_stress'):
            text+='原字段压力过线，但对数量含义敏感。'
        text+='仅检查原挂牌与当时的求购。未核实收货、可汰换时间或未来售价。'
    return text+'结束原因 '+info['stop_reason']+'。仅属观察，未确认交付、费用或盈利。'
