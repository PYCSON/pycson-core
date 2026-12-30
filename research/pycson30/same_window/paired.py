"""One bracketed observation. Two serial sweeps count once. Never certifies execution."""
import birthwindow, jointdeadline
from collections import defaultdict,Counter
import expiryproof, orderchange, screenproof, windowproof, countproof, identity, orderclock
import ten,cue,engine,join,exposure as exp,bands,verify as v
from verify import check
from itertools import pairwise

def by_order(p):
    return zip(p['diagnostic']['rows'],p['paired'],strict=True)

def offset(stamps):
    # A request occupies [a,b]. HTTP Date occupies [d,d+999].
    # There must be at least one common server-minus-local offset.
    return max(d-b for a,b,d in stamps),min(d+999-a for a,b,d in stamps)

def check_legacy_expiry(row,meta,response_ms):
    ts=meta.get('expires_ms')
    if ts is None:return None
    typ,unit,state=row['expiry']
    check(typ in ('integer','decimal') and unit in ('ms','s'))
    check(type(ts) is int and 10**12<=ts<10**13 and (unit!='s' or ts%1000==0))
    check(state==('expired' if ts<=response_ms else 'near' if ts<=response_ms+30000 else 'future'))


def decode(body,pin,now):
    check(set(body)=={'record','profiles','rendered'})
    r=body['record']; pages=r['pages']
    check(r['start']==pin.end and r['stop']<=min(pin.end+30000,now+300))
    check(r['format']=='pycson.buff.passive.1' and r['reason']=='complete' and not r.get('synthetic',False))
    check([p['goods'] for p in pages]==exp.G)
    diag=bands.scan(r)
    times=[p['stamp'] for p in pages]
    check(all(a[1]<b[0] for a,b in pairwise(times)) and times[-1][1]<=r['stop'])
    stats=Counter(); fees=Counter(); ids=set();mismatch=0;details=[];screens=[]
    for p,q in zip(pages,body['rendered'],strict=True):
        stats.update(p['stats'])
        check(len(p['paired'])==p['stats']['rows'])
        prices=defaultdict(list)
        for row,meta in by_order(p):
            keys={'profile','tag','fee','pay','cool','shown'}
            check(type(meta)is dict and set(meta)-{'shop','tm','ut','ep','dd','rp'} in (keys,keys|{'expires_ms'}))
            if 'rp' in meta:
                check(v.alias(meta['rp']) and 'ep' in meta and 'tm' in meta
                      and meta['fee']=='nominal' and row['expiry']==['null','unknown','unknown'])
            check(meta.get('shop') is None or (meta['profile'] and v.alias(meta['shop'])))
            check(not ('tm' in meta and 'expires_ms' in meta))
            check_legacy_expiry(row,meta,p['stamp'][1])
            check(v.alias(meta['tag']) and (meta['profile'] is None or v.alias(meta['profile'])))
            check(meta['fee'] in ('unknown','zero','nominal','other'))
            check(type(meta['pay']) is type(meta['cool']) is bool)
            fees[meta['fee']]+=1
            shown=meta['shown']
            check(shown is None or type(shown)is int and 0<=shown<=1000000)
            prices[row['fen']].append(shown)
            if row['link']=='linked':check(meta['profile']==row['user'] and row['user'])
            if row['link'] not in ('linked','mismatch'):check(meta['profile'] is None)
            if row['user']:ids.add(row['user'])
            mismatch+=row['link']=='mismatch'
        screens.append(screenproof.validate(p,q,prices))
        present=[x for group in prices.values() for x in group if x is not None]
        details.append(dict(goods=p['goods'],stamp=p['stamp'],shown_positive=sum(x>0 for x in present),
             shown_unattributed=p['stats']['rows']-len(present),
             real_zero=sum(r['real'][1]==0 for r,m in by_order(p)),
             expiry_null=sum(r['expiry'][0]=='null' for r,m in by_order(p)),
             frozen_positive=sum(bool(r['frozen'][1]) for r,m in by_order(p)),
             pay_fields=sum(m['pay'] for m in p['paired']),cooldown_fields=sum(m['cool'] for m in p['paired'])))
    audit=engine.summaries(body,dict(rows=stats['rows'],all_rows_by_fields=stats,
                           profile_mismatch=mismatch,distinct_raw_ids=len(ids)))
    if any(x['kind']!='legacy' for x in screens):audit['order_screen']=screenproof.audit(pages,screens)
    audit.update(stages=diag['source_check']['stage_counts'],conditions=diag['input_audit'][0],
                 fee_observations=dict(fees),pages=details,window_key=diag['window_key'])
    # Keep the input intact and avoid interpreting changing clock margins as a book refresh.
    pages=[dict(p,paired=[m.copy() for m in p['paired']]) for p in pages]
    # Never let this diagnostic alias affect equality, eligibility or logging.
    fixed=[]
    for page in pages:
        tags={}
        for row,meta in by_order(page):
            oid=row['oid']
            tag=meta.pop('rp',None)
            if oid and tag:tags[oid]=tag if oid not in tags else None
        fixed.append(tags)
    sources=expiryproof.extract(pages,audit)
    birth=birthwindow.capture(pages)
    changes=orderchange.extract(pages,audit)
    audit['order_clock'],births,fresh=orderclock.audit(pages,pin.end,offset(times),by_order)
    result=dict(_fixed=fixed,_birth=birth,expiry_sources=sources,pages=pages,stamps=times,stop=r['stop'],audit=audit,
                born_here=births,fresh_null=fresh,changes=changes,material_end=pin.end)
    screenproof.pin_mode(result)
    jointdeadline.apply(result,by_order)
    for page in pages:
        for meta in page['paired']:meta.pop('tm',None)
    return result

def conflicts(*rounds):
    fwd,rev=defaultdict(set),defaultdict(set)
    for rnd in rounds:
        for p in rnd['pages']:
            for row,m in by_order(p):
                u,w=row['user'],m['profile']
                if u and w:fwd[u].add(w);rev[w].add(u)
    bad={u for u,names in fwd.items() if len(names)>1}
    for w,us in rev.items():
        if len(us)>1:bad.update(us)
        # Key of a different observed profile masquerading as someone's nested ID.
        if w in fwd and us!={w}:bad.update(us);bad.add(w)
    own={v for rnd in rounds for p in rnd['pages'] for r,m in by_order(p)
             if m.get('cancel_action') for v in (r['user'],m['profile']) if v}
    if own:
        bad.update(own)
        bad.update(u for u,profiles in fwd.items() if profiles & own)
    return bad

def eligible(row,m,bad):
    return (not m.get('supply_block') and not m.get('clock_block') and bands.exposure(row) and row['user'] not in bad and m['profile'] and
        row['link'] in ('mismatch','linked') and m['shown'] and m['shown']<=row['num'][1])

def freeze(rnd,exclude=None,accept=None):
    """First-pass selection uses neither the second response nor its wear edges."""
    bad=conflicts(rnd)|(exclude or set());base=bands.bounds(exp.PR);maps=bands.mapping(exp.PR)
    per=[];edges=set(base)
    for page in rnd['pages']:
        entries=[]
        for row,m in by_order(page):
            span=bands.intersection(row['cond'],maps[page['goods']],base)
            if span and eligible(row,m,bad) and (accept is None or accept(row,m)):
                entries.append((span,row,m));edges.update(span)
        per.append(entries)
    frozen=[]
    for lo,hi in pairwise(sorted(edges)):
        books=[]
        for book in per:
            best={}
            for (a,z),r,m in book:
                if not a<=lo<z:continue
                uid=r['user']
                if uid not in best or r['fen']>best[uid][0]['fen']:best[uid]=(r,m)
            # Original page order breaks equal prices. No tie re-selection on return.
            books.append(sorted(best.values(),key=lambda rm:-rm[0]['fen']))
        frozen.append((lo,hi,books))
    return frozen

def timecheck(first,second):
    left,right=first['stamps'],second['stamps']
    a,b=left[-1][1],right[0][0]
    check(b>=first['stop']+2000 and b>a and second['stop']>first['stop'])
    early=max(s[2]+1000 for s in left); late=min(s[2] for s in right)
    lo,hi=offset(left+right)
    ok=early<=late and lo<=hi and max(t[2] for t in left+right)-min(t[2] for t in left+right)<=30000
    return dict(compatible=ok,local_gap_ms=[a,b],server_gap_ms=[early,late],offset_range_ms=[lo,hi],
        cut_local_ms=(a+b)//2 if ok else None,continuous_presence_proven=False)

def reason(r,m,item,bad):
    if not item:return 'order_gone'
    s,n=item
    if s['user']!=r['user']:return 'buyer_changed'
    if not n['profile'] or m['profile']!=n['profile'] or r['user'] in bad:return 'profile_conflict'
    if s['fen']!=r['fen']:return 'price_changed'
    if s['cond']!=r['cond'] or m['tag']!=n['tag'] or any(m[k]!=n[k] for k in ('fee','pay','cool')):return 'terms_changed'
    if not n['shown'] or n['shown']!=m['shown']:return 'shown_quantity'
    if any(s[k]!=r[k] for k in ('num','real','frozen')):return 'quantity_changed'
    if not eligible(s,n,bad):return 'no_longer_visible'
    return None

def fields_complete(r,m):
    # More diagnostics only. Agreement with the displayed count does not imply
    # a seller is eligible or that cash settlement is available.
    return r['cond'][0]=='none' and not windowproof.missing(r,m)

def aligned(r,m):
    # Only called after the wear intersection. Presence of fields never means
    # a payment route works, an asset has arrived or any fee is contractual.
    return r['cond'][0] in ('none','wear') and not windowproof.missing(r,m)

def current_fields(rnd,bad,x,g,cost,links=None):
    """Independently screen today's rows BEFORE reducing per account.
    x, family counts and prices remain the original B lock, even in C and D.
    No assumptions about delivery dates, usable inventory or future bids.
    """
    def book(accept):
        return next(b for lo,hi,b in freeze(rnd,bad,accept) if lo<=x<hi)
    usable=book(aligned)
    plain=book(fields_complete)
    rate=ten.rate(usable,g,cost)
    # Sensitivity only. Keep the actual eligibility gate. Rebuild from
    # raw rows BEFORE price priority and buyer deduplication so another
    # complete order by the same account can survive at its own lower bid.
    both=book(lambda r,m: aligned(r,m) and r['qty_ok'] and r['real'][1]==m['shown'] and
              r['num'][1]-r['real'][1]-r['frozen'][1]>=1)
    if 'order_screen' in rnd['audit']:
        # The stricter comparison is local to this read and the original ten.
        # It does not replace the historic price-only pressure diagnostic.
        good={p['goods'] for p in rnd['pages'] if p.get('screen',{}).get('kind')=='keyed'}
        keyed=[b if p['goods'] in good else [] for b,p in zip(both,rnd['pages'],strict=True)]
        if links is not None:keyed=links.reduce(keyed)
        price_check=ten.rate(keyed,g,cost)
        direct=dict(depth=list(map(len,keyed)),
             pressure=price_check[0] if price_check else None,remaining_verified=False,
             after_removal_234_fen=[[r['fen'] for r,m in b[2:5]] for b in keyed])
    counter=ten.rate(both,g,cost)
    robust=dict(depth=list(map(len,both)),
            after_removal_234_fen=[[r['fen'] for r,m in p[2:5]] for p in both],
            pressure=counter[0] if counter else None,quantity_verified=False)
    report=windowproof.coverage(rnd,bad,eligible,by_order,at=x)
    check(report['closest_depth_only']['aligned']==list(map(len,usable)))
    detail={}
    if links is not None:
        def reprice(books):
            merged=links.reduce(books)
            q=ten.rate(merged,g,cost)
            return dict(depth=list(map(len,merged)),pressure=q[0] if q else None,
                     after_removal_234_fen=[[r['fen'] for r,m in p[2:5]] for p in merged])
        detail['identity']=dict(aligned=reprice(usable),both=reprice(both),
               depth_only=links.bound(rnd,eligible,by_order,x),
               shop_coverage_complete=links.covered(usable),independent_control_verified=False)
    if 'order_screen' in rnd['audit']:detail['order_bound_both']=direct
    return dict(**detail,depth=list(map(len,usable)),both_count_models=robust,plain_depth=list(map(len,plain)),
                missing_product_slots=report['minimum_missing_product_slots'],
                display_only_bounds=report['display_only_bounds'],
                diagnostic_minimal_omissions=report['diagnostic_minimal_omissions'],
                wear_in_top5=[sum(r['cond'][0]=='wear' for r,m in p[:5]) for p in usable],
                after_removal_234_fen=[[r['fen'] for r,m in p[2:5]] for p in usable],
                pressure=rate[0] if rate else None,execution_verified=False),plain

def evaluate(first,second,frozen):
    timing=timecheck(first,second);bad=conflicts(first,second)
    again=[{r['oid']:(r,m) for r,m in by_order(p) if r['oid']} for p in second['pages']]
    result=[]
    for lo,hi,books in frozen:
        counts=list(map(len,books))
        seg=dict(x_ge=str(lo),x_lt=str(hi),first_depth=counts,held=[],after_leader=[],fields_complete=[],
                 drop_by_title=[],status='thin_first')
        result.append(seg)
        if min(counts)<5:continue
        if not timing['compatible']:seg['status']='clock_conflict';continue
        for book,index in zip(books,again,strict=True):
            drops=Counter();held=remaining=fields=0
            for rank,(r,m) in enumerate(book[:5]):
                item=index.get(r['oid'])
                miss=reason(r,m,item,bad)
                if miss:drops[miss]+=1;continue
                held+=1;remaining+=rank>0
                fields+=fields_complete(r,m) and fields_complete(*item)
            seg['held'].append(held);seg['after_leader'].append(remaining)
            seg['fields_complete'].append(fields);seg['drop_by_title'].append(dict(drops))
        seg['all_original_ranks_2_to_5_present']=min(seg['after_leader'])==4
        if min(seg['held'])<5:seg['status']='lost_originals';continue
        # Only this *fixed* set is stressed, never a replacement order from pass two.
        ranks=[[r['fen'] for r,m in book[:5]] for book in books]
        caps=v.caps(ranks)
        seg.update(status='observed_twice_only',visible_after_removal_234_fen=[x[2:]for x in ranks],
          same_leader_on_all=len({book[0][0]['user'] for book in books})==1,
          ceiling_mills=[dict(gallery=c['collection_counts'][0],cs20=c['collection_counts'][1],
              max_face_mills=c['face_cap_mills']) for c in caps])
    return timing,len(bad),result

def base_view(first,second=None):
    start=first['stamps'][0][0];last=(second or first)['stamps'][-1][1]
    key=first['audit']['window_key']
    return dict(window_key=key,start_ms=start,last_ms=last,span_ms=last-start,
      material_end_inclusive_ms=[last-30000,start],goods=exp.G,
      first=first['audit'],second=second['audit'] if second else None,
      segments=[],buyer_confirmed=False,remaining_verified=False,fees_settled=False,
      executable=False,locked_ten=False,CD_verified=False)

def marked(first,second,locked):
    # Exact same ten, family weights, wear, cost. Rebuild each exit book from
    # its own observed accounts. Old offer persistence stays a separate diagnostic.
    bad=conflicts(first,second);x=sum(r.wear for r in locked)/10
    g=sum(r.family==0 for r in locked);cost=sum(r.cost for r in locked)
    passes=[]
    links=identity.Links([first,second])
    for rnd in (first,second):
        book=next(b for low,high,b in freeze(rnd,bad) if low<=x<high)
        res=ten.rate(book,g,cost)
        fields,_=current_fields(rnd,bad,x,g,cost,links)
        passes.append(dict(current_aligned=fields,visible_depth=list(map(len,book)),
            field_complete_depth=fields['plain_depth'],
            top5_fields_complete=all(len(b)>=5 and all(fields_complete(r,m) for r,m in b[:5]) for b in book),
            after_removal_234_fen=[[r['fen'] for r,m in b[2:5]] for b in book],
            pressure=res[0] if res else None))
    return dict(reads=passes,replaced_materials=0,account_control_verified=False,live_balance_verified=False,
                same_ten_pressure_line_both=all(bool(p['pressure'] and p['pressure']['pressure_line_stress']) for p in passes))

class Pair(engine.One):
    def first(self,body):
        check(self.state=='armed');self.state='checking'
        first=decode(body,self.pin,self.now());self.left=first
        # Lock evidence basis before material optimization. Do not reselect on
        # B2 or infer missing first-read fields from later readings.
        evidence=windowproof.coverage(first,conflicts(first),eligible,by_order)
        links=identity.Links([first])
        evidence['identity']=dict(mapping=links.stats,depth_only=links.bound(first,eligible,by_order))
        first['audit']['first_coverage']=evidence
        self.use_fields=evidence['common_five']
        if first.get('supply_mode'):
            evidence['supply_field_coverage_only']=True
        self.basis='aligned_now' if self.use_fields else 'visible_diagnostic_only'
        first['audit']['basis']=self.basis
        self.fixed=freeze(first,accept=aligned if self.use_fields else None)
        check(any(min(map(len,b))>=5 for _,_,b in self.fixed)==evidence['visible_common_five'])
        reason=None
        a,z=offset(first['stamps'])
        if a>z:reason='clock_conflict'
        elif not any(min(map(len,books))>=5 for _,_,books in self.fixed):reason='no_common_five'
        elapsed=first['stop']-first['stamps'][0][0]
        self.after=first['stop']+2000
        gated=hasattr(self,'pool')
        if not reason and gated:reason=self.early_check(first)
        if not reason and not gated and max(self.now(),self.after)+elapsed+400>self.pin.end+30000:reason='time_budget'
        self.locked=None;self.ten={'status':'not_evaluated','basis':self.basis}
        if not reason:
            with cue.read(self.path) as db:
                if cue.arm(db,self.now())[1]!=self.pin.sid:raise cue.Stop('采集已变化。')
                fixed8=getattr(self,'prelocked8',None)
                if fixed8:
                    lots,counts=self.pool if gated else ten.material(db,self.pin,first['stop'],supplements=True)
                    if ten.losses(db,self.pin,self.pin.end,first['stop'],fixed8):
                        lots=[]
                        counts=dict(counts,retained_buckets=0,fixed_loss=True)
                else:
                    lots,counts=self.pool if gated else ten.material(db,self.pin,first['stop'])
            if counts['retained_buckets']<8 or counts['distinct_buckets']<10:
                reason='material_drop'
            else:
                decide=self.fixed_decision if fixed8 else ten.decide
                self.ten,self.locked=decide(lots,self.fixed,first['stop'],require_new=self.use_fields or gated,
                        links=links if self.use_fields or gated else None)
                self.ten.update(basis=self.basis,requires_one_or_two_nonretained=self.use_fields and not gated and fixed8 is None,
                                requires_one_or_two_supplements=self.use_fields or gated or bool(fixed8))
                if self.use_fields and self.locked:
                    check(8<=sum(r.base for r in self.locked)<=9)
                if self.use_fields and self.ten['status']=='undecided':reason='field_timeout'
                if self.use_fields and self.ten['status']=='recheck' and not self.ten['stage_or_better']:
                    reason='field_below_stage'
                if self.use_fields and self.ten['status']=='recheck' and self.ten['stage_or_better']:
                    joint=self.ten['pressure_example']['identity_pressure']
                    if joint is None:reason='first_identity_depth'
                    elif not joint['pressure_stage']:reason='first_identity_stage'
                if self.ten['status'] in ('no_ten','below_stage_even_relaxed'):
                    reason=self.ten['status']
            self.ten.update(materials=counts)
            if not reason and gated:
                reason=self.verify_first(first) if self.locked else 'field_timeout'
            if not reason and not gated and max(self.now(),self.after)+elapsed+400>self.pin.end+30000:reason='time_budget'
        if reason:
            view=base_view(first)
            view['segments']=[dict(x_ge=str(a),x_lt=str(b),first_depth=list(map(len,books)),status='single_read_only')
                            for a,b,books in self.fixed]
            self.record('result',dict(format='pycson.ten.1',exit_observation=view,gate=self.gate,first_decision=self.ten,
                primary_sample_key=view['window_key'],fee_scenario_only=True,
                material_end=self.pin.end,stop_reason=reason,paired_windows=0,material_check={'status':'not_tested'}))
            self.state='skipped'
            return dict(ok=True,again=False)
        self.state='pinned'
        return dict(ok=True,again=True,after=self.after)
    def finish(self,body):
        check(self.state=='pinned');self.state='checking'
        second=decode(body,self.pin,self.now());self.right=second
        screenproof.pin_mode(second,self.left)
        view=base_view(self.left,second)
        cue.validate(view,self.pin)
        timing,bad,segments=evaluate(self.left,second,self.fixed)
        view.update(clock=timing,excluded_mapping_ids=bad,segments=segments,
            same_visible_rows_by_product=[p['diagnostic']['rows']==q['diagnostic']['rows'] and
            p['paired']==q['paired'] for p,q in zip(self.left['pages'],second['pages'],strict=True)],
            live_refresh_proven=False)
        # Compare raw availability separately so a missing former leader is not
        # silently treated as the loss of one of the four actual fallback orders.
        view['original_fallbacks_seen_twice']=any(s.get('all_original_ranks_2_to_5_present') for s in segments)
        print('两遍只作一次观察。正在核对原买单与同轮材料。',flush=True)
        review=None
        while True:
            with cue.read(self.path) as db:
                result=cue.finish(db,self.pin,view,self.now())
                if result and self.locked and timing['compatible'] and result['material_check']['status']=='AB_clock_only':
                    through=second['stop'] if hasattr(self,'pool') else view['last_ms']
                    review=ten.survived(db,self.pin,getattr(self,'origin',self.left['stop']),through,self.locked)
                    if hasattr(self,'pool'):
                        self.gate['before_pages']['through_second']=review['not_invalidated']
            if result:break
            self.sleep(.75)
        m=result['material_check']
        ok=timing['compatible'] and m['status']=='AB_clock_only'
        support=bool(review and review['not_invalidated']==10)
        if support:
            review.update(marked(self.left,second,self.locked))
            review['time_bracket']=orderclock.bracket(self.left,second,self.locked,
                identity.Links([self.left,second]),conflicts(self.left,second),by_order,reason,eligible)
            if self.left.get('supply_mode'):
                review['time_bracket']['quantity_basis']='action_remaining'
                review['button_repeat']=screenproof.repeat(self.left,second,self.locked,
                    identity.Links([self.left,second]),conflicts(self.left,second),by_order,reason,eligible)
            review['recheck_basis']=self.basis
            review['identity_both_stage']=self.use_fields and all(bool(
                p and p['pressure_stage']) for p in
                (q['current_aligned']['identity']['aligned']['pressure'] for q in review['reads']))
            review['aligned_both_stage']=self.use_fields and all(bool(
                q['current_aligned']['pressure'] and q['current_aligned']['pressure']['pressure_stage'])
                for q in review['reads'])
        # These fields are pressure observations only. Never promote missing
        # account / availability / fee evidence, even in two favorable sweeps.
        if m['status']=='AB_clock_only':
            for k in ('screen','unresolved','support_only'):
                if k in m:m['legacy_B_only_'+k]=m.pop(k)
        result['display_changes']=(countproof.series([self.left,second],conflicts(self.left,second))
            if ok else dict(status='timing_unverified',remaining_verified=False))
        result.update(format='pycson.ten.1',gate=self.gate,material_end=self.pin.end,
            first_decision=self.ten,original_ten_check=review,paired_windows=int(ok),
            material_count_possible=support,
            joint_observed_depth=bool(support and all(r['pressure'] for r in review['reads'])),
            fee_scenario_only=True,fee_parameters=dict(CNY_per_USD=str(float(v.FX)),
            sale_fraction='0.015',withdraw_fraction='0.01',cash_haircuts=['0.01','0.01'],
            fixed_usd='1',buy_multiplier='1.039',buy_fixed_usd='.35',annual_carry='.05',
            days=14,cost_stress='1.01'),primary_sample_key=view['window_key'],independent_followups=0)
        self.record('result',result);self.state='finished'
        return dict(ok=True,matched=ok)

def present(data):
    if 'ten_window' in data:
        import tenwindow
        return tenwindow.present(data['ten_window'])
    if data.get('live8',{}).get('depth_after_price_stop'):
        return '原十件未过收益条件，保留首读结论。仅核对原八件的买单深度，不进入 C、D。'
    if 'repeat8' in data:return '首读未齐十件，仅核对原八九件与四页求购。'

    q=data.get('gate',{}).get('before_pages')
    if data.get('stop_reason')=='prefix_bound':
        z=q['prefix_bound']
        label={'zero_supply':'剔除逐单核对的零余量后，原材料可达磨损无法同时满足每品五个账号',
               'depth':'共同磨损下账号上限不足五组','floor':'第四组回款上限不足 12 美元',
               'stage':'集中度限制下第三笔乐观上界低于阶段线'}[z['reason']]
        return f"首遍读到第 {z['pages']} 页停止。{label}。没有锁炉或新增完整窗口。"
    if q and data.get('exit_pages')==0:
        return {'feed_gap':'材料动态断流。','no_time_for_pair':'扣除扫描时间，剩余时间不足。',
            'no_fit_in_time':'可用时间内没有读到相容的 8+2 或 9+1。',
            'wear_search_incomplete':'检查磨损超时，结果未知。'}[q['status']]+'没有打开商品页。'
    if data.get('exit_pages')==0:return engine.present(data)
    if data.get('stop_reason') in ('before_material','batch_elapsed','first_lost','feed_gap','incomplete_b'):
        return {'before_material':'求购首读早于材料准备完成。','batch_elapsed':'从批次开始已超过 30 秒。',
            'first_lost':'首读期间原十件已不齐或涨价。','feed_gap':'材料动态断流。',
            'incomplete_b':'未收齐合格的两遍观察。'}[data['stop_reason']]+'不换料，未确认同窗。'
    if data.get('stop_reason'):
        basis=data.get('first_decision',{}).get('basis')
        label='按首读字段相符的买单检查 8+2 或 9+1。' if basis=='aligned_now' else '字段不足，仅作可见价对照。'
        return label+{'first_identity_depth':'同源合并压力下有产物不足五组。','first_identity_stage':'同源合并后未过阶段线。','field_timeout':'首读字段筛选后求解超时，结果未知。','field_below_stage':'首读字段相符的补料组合未过阶段线。','material_drop':'首读可见材料不足。','clock_conflict':'首读时间不一致。','time_budget':'30 秒内预计无法完成复核。',
                'no_ten':'在本次口径下没有相容的十件组合。',
                'below_stage_even_relaxed':'首读可见情景的第三笔乐观上界低于 −1 美元。',
                'no_common_five':'首读未找到同磨损下四页各五个可核对账号。'}[data['stop_reason']]+'没有继续访问。'
    if not data.get('paired_windows'):return '两遍时间或材料连续性未通过，未确认整炉。'
    if not data.get('original_ten_check'):return '未完成首读求解，无法排除或确认整炉。'
    review=data['original_ten_check']
    if not data.get('material_count_possible'):return '原十件中仅 %d 件未发现失效，未替换。'%review['not_invalidated']
    if data['first_decision'].get('basis')=='aligned_now':
        return '首读按字段筛选后锁定原十件。'+('两次均过阶段线。' if review['aligned_both_stage'] and review['identity_both_stage'] else '复核未过。')+'仅为报价估算，未证实成交。'
    return '字段不足，仅作可见价对照。原十件未发现失效，两遍按各自当时买单去重撤首。'+('四页均有五个可见代号。' if data['joint_observed_depth'] else '至少一页可见代号不足五个。')+'仅供压力分析，买家、交割和实收均未确认。'
