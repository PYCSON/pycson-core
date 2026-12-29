"""Read only the new first-group evidence. No cross-venue offers, no execution flag."""
from fractions import Fraction as F
from itertools import pairwise
import json, time, zlib, os, tempfile
import bands, cue, exposure, join, ten, verify as v, waxhold, waxwire
from verify import check
BASE=bands.bounds(exposure.PR)
TRANS=list(bands.mapping(exposure.PR).values())
assert tuple(v.profile_info(exposure.PR)[0].values())==waxwire.NAMES

class Skip(Exception):pass

def timing(pages,ask,end,begin):
    # One second of application cache applies even if Age is absent.
    # Date has 1 s precision. Require a common plausible clock offset.
    if not pages:raise Skip('missing_group')
    first=last=None
    low,high=-5000,5000
    public=mine=0
    prior=None
    for own,stamp,count in pages:
        check(type(own) is bool and type(count) is int and 0<=count<=100)
        if stamp is None:raise Skip('clock_or_cache_unknown')
        a,b,d=stamp
        check(all(type(x) is int and x>0 for x in stamp) and d%1000==0)
        if not begin<=a<=b<=end+1 or (last and a<last):raise Skip('bad_clock')
        if own:
            if not public:raise Skip('own_first')
            mine+=1
        elif mine:raise Skip('public_after_own')
        else:
            if prior is not None:raise Skip('cross_page')
            public+=count
        if prior is not None and prior[0]==own and prior[1]!=100:raise Skip('bad_paging')

        first=first or a
        last=b
        low=max(low,d-b)
        high=min(high,d+999-a+1000)
        prior=(own,count)
    if (prior[0] and prior[1]==100) or (public and not mine):raise Skip('incomplete_exclusion')
    if low>high:raise Skip('date_mismatch')
    if not public:raise Skip('empty_group')
    # ask is truncated to ms by journal316. Round the cutoff against inclusion.
    if first-1000<=ask or last>ask+30000:raise Skip('outside_30s')
    return dict(cut=first-1001,last=last,first_ms=first,ask_end_ms=ask,
                group_span_ms=last-ask,all_batches_ms=end-ask,
                offset_range_ms=[low,high],pages=len(pages),head_full=public==100,first_date=pages[0][1][2])

def prepare(rows):
    seen=set()
    accepted=[]
    for i,k,u,p,q,span,allow in rows:
        check(type(i)is int and 0<=i<4 and v.alias(u) and v.alias(k) and k not in seen)
        check(v.number(q) and q<=250 and v.number(p) and p<10**9 and type(allow)is bool)
        seen.add(k)
        interval=BASE
        if span is not None:
            try:interval=bands.intersection(['wear',span],TRANS[i],BASE)
            except ValueError:continue
        if interval:accepted.append((i,k,u,p,interval,span is None))
    return accepted

def ladder(rows,x,only_plain=False):
    # Active tested orders can move within and across pages. Filter before dedup.
    books=[{} for _ in range(4)]
    for i,k,u,p,(lo,hi),plain in rows:
        if (plain or not only_plain) and lo<=x<hi:
            if (p,k)>books[i].get(u,(0,'')):books[i][u]=(p,k)
    return [sorted(((p,u,k) for u,(p,k) in d.items()),reverse=True) for d in books]

def segments(rows):
    ends=sorted({*BASE,*(t for r in rows for t in r[4])})
    if len(ends)>256:raise Skip('band_limit')
    return [(a,b,ladder(rows,a)) for a,b in pairwise(ends)]

def shortage(book):return sum(max(0,5-len(b)) for b in book)

def evidence(rows,x):
    a=ladder(rows,x,True)
    b=ladder(rows,x)
    return dict(plain_accounts=list(map(len,a)),accounts=list(map(len,b)),
                missing_after=shortage(b),missing_plain=shortage(a),
                mean=str(x),remaining_evidenced_orders=sum(lo<=x<hi for *_,(lo,hi),plain in rows))

def purchase_cost(cost):
    paid=F(cost,1000)
    spend=(paid*F('1.039')+F('.35'))*v.CARRY
    if paid<5:spend+=(5-paid)*(F('1.039')*v.CARRY-F('.985')*F('.99'))
    return spend

def cash(p,sale):
    return F('.99')*(F(p,1000)*F(100-sale,100)*F('.985')*F('.99')-F('.99'))

def calc(books,g,cost,sale=6,*,price_bounds=False):
    """The 3.27 Waxpeer fee model, with explicit mobile / unconfirmed fee cases."""
    check(1<=g<=9 and len(books)==4 and sale in (2,6))
    if shortage(books):return None
    check(all(len({u for _,u,_ in b})==len(b) and b==sorted(b,reverse=True) for b in books))
    weights=[F(g,20)]*2+[F(10-g,20)]*2
    net=[[cash(p,sale) for p,_,_ in b[2:5]] for b in books]
    revenue=[sum(w*y[i] for w,y in zip(weights,net)) for i in range(3)]
    spend=purchase_cost(cost)
    base=[y-spend for y in revenue]
    stress=[y-F('1.01')*spend for y in revenue]
    ok=(min(y[1] for y in net)>=12 and all(w*y[0]<=F('.45')*(revenue[1]+w*(y[0]-y[1]))
                                         for w,y in zip(weights,net)))
    price_line=lambda a:a[0]>=1 and a[1]>0 and a[2]>=0
    line=lambda a:ok and price_line(a)
    out=lambda seq:[round(float(y),6) for y in seq]
    result=dict(sale_pct=sale,controls=ok,net234=out(base),stress234=out(stress),
                stage=ok and base[1]>=-1,line=line(base),stress_line=line(stress))

    if price_bounds:
        result['price_misses']=[tag for tag,passed in [('stage',base[1]>=-1),
            ('strict',price_line(base)),('stress',price_line(stress))] if not passed]
    return result

def choose(items,rows,deadline,require_cut=False):
    search=ten.Finder(items)
    priority=locked=None
    for lo,hi,b in segments(rows):
        if shortage(b):continue
        for g in range(1,10):
            if time.perf_counter()>deadline:raise ten.Incomplete()
            picked=search.minimum(g,lo,hi,deadline,require_new=True,require_cut=require_cut)
            if not picked:continue
            face=sum(x.cost for x in picked)
            model=calc(b,g,face)
            score=(model['stress_line'],model['line'],model['stage'],model['stress234'][1],-face)
            if priority is None or score>priority:
                priority=score
                locked=picked
    return locked

def confirm_clock(t,repeat,end):
    if not repeat:raise Skip('no_second_head')
    if len(repeat['pages'])!=1:raise Skip('bad_second_page')
    own,stamp,n=repeat['pages'][0]
    if own is not False or type(n)is not int or not 0<=n<=100:raise Skip('bad_second_page')
    if stamp is None:raise Skip('repeat_clock_missing')
    a,b,d=stamp
    check(all(type(x) is int and x>0 for x in stamp) and d%1000==0)
    low,high=t['offset_range_ms']
    low,high=max(low,d-b),min(high,d+999-a+1000)
    if not a<=b<=end+1 or d<=t['first_date'] or low>high:raise Skip('repeat_date_mismatch')
    if a-1000<=t['last']:raise Skip('repeat_cache_overlap')
    if b-t['ask_end_ms']>30000:raise Skip('repeat_outside_30s')
    return dict(t,exclusion_end=t['last'],last=b,pages=t['pages']+1,repeat_start=a,repeat_date=d,
                repeat_full=n==100,repeat_span_ms=b-t['ask_end_ms'],offset_range_ms=[low,high])

def midpoint(db,pin,t,mid,locked,identity):
    from collections import Counter
    asked=mid['asked']
    check(type(asked) is list and len(asked)<=1000 and all(v.alias(k) for k in asked))
    requested=set(asked)
    check(len(requested)==len(asked))
    if not asked:raise Skip('no_target_queried')
    if mid['stamp'] is None:raise Skip('mid_clock_unknown')
    a,b,d=mid['stamp']
    check(all(type(z) is int and z>0 for z in (a,b,d)) and d%1000==0)
    if not t['exclusion_end']<a<=b<t['repeat_start']-1000:raise Skip('mid_overlap')
    low,high=t['offset_range_ms']
    # /check-availability is live. No extra one second for backend cache.
    low,high=max(low,d-b),min(high,d+999-a)
    if low>high or not t['first_date']<d<t['repeat_date']:raise Skip('mid_date_mismatch')
    t.update(mid_start=a,mid_end=b,mid_date=d,offset_range_ms=[low,high])
    names=dict(db.execute('select n,name from instrument'))
    inventory={}
    for r in mid['rows']:
        n,k,price,wear,paint,seed,delivery=r
        check(k in requested and k not in inventory and v.number(n) and v.number(price)
              and price<10**9 and type(wear) in (int,float) and 0<=wear<=1
              and all(x is None or type(x) is int and 0<=x<2**31 for x in (paint,seed)))
        inventory[k]=r
    frames,_=cue.material_hash(db,pin.seq)
    start=join.read_frame('asks',*frames[-1][5:7])
    reasons=Counter()
    no_seed=0
    for lot in locked:
        k=lot.key
        row=inventory.get(k)
        before=start.get(k)
        if k not in requested:reasons['not_queried']+=1
        elif row is None:reasons['absent_or_rejected']+=1
        elif row[2]>lot.cost:reasons['price_rose']+=1
        elif row[0]!=lot.n or join.shape(row,names)!=(lot.family,lot.wear,*lot.bucket):
            reasons['wear_title_or_delivery']+=1
        else:
            # paint_seed is not in the published live listing contract.
            # Missing everywhere stays unknown. Never erase a previous value.
            attrs=identity.setdefault(k,[lot.paint,lot.seed])
            if row[5] is None:no_seed+=1
            why=None
            for j,value in enumerate(row[4:6]):
                known={x for x in (attrs[j],before[4+j] if before else None,value) if x is not None}
                if len(known)>1:why='paint_or_seed';break
                if value is None and (j==0 or known):why='identity_incomplete';break
                attrs[j]=value
            if why:reasons[why]+=1
    return dict(queried=len(asked),qualified=len(inventory),original_ok=10-sum(reasons.values()),
                reasons=dict(reasons),seed_unavailable=no_seed,before_repeat_cache_ms=t['repeat_start']-1000-b)

def match(first,second):
    # Verify both orders independently before joining. Each seat must retain
    # the exact account/order/product, wear terms and unlocked eligibility.
    prepare(first)
    prepare(second)
    current={r[1]:r for r in second}
    result=[]
    for r in first:
        i,k,u,p,q,span,allow=r
        y=current.get(k)
        if y is None:continue
        if i!=y[0] or u!=y[2]:raise Skip('order_binding_conflict')
        if span!=y[5] or allow!=y[6]:continue
        result.append([i,k,u,min(p,y[3]),min(q,y[4]),span,allow])
    return result

def compatible(raw,x):
    good={k for _,k,_,_,(lo,hi),_ in prepare(raw) if lo<=x<hi}
    return [r for r in raw if r[1] in good]

def seatkey(r):
    i,k,u,_,_,span,allow=r
    return (i,k,u,None if span is None else tuple(span),allow)

def ranked(rows):
    # Highest bid per account. For equal prices use first response order,
    # never the process-local hash of a buyer or listing.
    books=[{} for _ in range(4)]
    for r in sorted(rows,key=lambda r:-r[3]):
        books[r[0]].setdefault(r[2],r)
    return [list(b.values()) for b in books]

class Seats:
    """Within one frozen basket, intersect exact tickets before owner dedup.
    Use the current pair's prices only. No lookup, substitution or B selection.
    """
    def __init__(self):
        self.anchor=None
        self.live={}
        self.owners=set()
        self.rounds=0
        self.views=[]
        self.full_seen=False

    def read(self,first,second,agreed,x,g,cost,full):
        left,right,pair=[compatible(raw,x) for raw in (first,second,agreed)]
        self.views.append((left,right,pair))
        self.full_seen |= bool(full)
        now=ranked(left)
        check(all(len(b)>=5 for b in now))
        if self.anchor is None:
            self.anchor=now
            self.live={seatkey(r):r[4] for r in left}
            self.owners={(r[0],r[2]) for r in left}
        self.rounds+=1
        # Owner continuity can survive a new order or a changed filter.
        for side in (left,right):
            self.owners.intersection_update((r[0],r[2]) for r in side)
        remaining={seatkey(r):r[4] for r in pair}
        self.live={k:min(q,remaining[k]) for k,q in self.live.items() if k in remaining}
        keep=[r for r in pair if seatkey(r) in self.live]
        book=ladder(prepare(keep),x)
        counts=list(map(len,book))
        current=ladder(prepare(pair),x)
        def witness(b,seen):
            r=b[4]
            tied=[y for y in b if y[3]==r[3]]
            return dict(fifth_mills=r[3],tie_accounts=len(tied),
                ties_retained=sum(seatkey(y) in seen for y in tied),
                order_retained=seatkey(r) in seen,initial_remaining=r[4],
                min_remaining=seen.get(seatkey(r)),
                top5_orders_retained=sum(seatkey(y) in seen for y in b[:5]))
        detail=[]
        for i,b in enumerate(self.anchor):
            original=witness(b,self.live)
            original['account_retained']=(i,b[4][2]) in self.owners
            detail.append(dict(b_first=original,round_first=witness(now[i],remaining),
                stable_fifth_mills=book[i][4][0] if counts[i]>=5 else None,
                pair_fifth_mills=current[i][4][0] if len(current[i])>=5 else None))
        return dict(reads=2*self.rounds,full_head_seen=full,accounts=counts,
            owner_only_depth=[sum(j==i for j,u in self.owners) for i in range(4)],
            missing=shortage(book),by_product=detail,
            no_app=calc(book,g,cost),with_app=calc(book,g,cost,2))

def health(db,sid,at,last):
    stamps=[at]
    for t,k,n in db.execute('select ms,kind,value from health where sid=? and ms between ? and ? order by ms',
                             (sid,at,last)):
        if k in join.BAD or k=='traffic' and not n:raise Skip('interrupted')
        if k=='traffic':stamps.append(t)
    stamps.append(last)
    if len(stamps)<3 or max(b-a for a,b in pairwise(stamps))>8000:raise Skip('traffic_gap')

def restrict_view(primary,subset,indices,clock,after=False):
    """One source per product. No offset stitching, same assignment on both sides."""
    check(len(subset['pages'])==1)
    own,stamp,count=subset['pages'][0]
    check(own is False and type(count) is int and 0<=len(subset['rows'])<=count<=100)
    if stamp is None:raise Skip('subset_clock_unknown')
    a,b,d=stamp
    check(all(type(z) is int and z>0 for z in stamp) and d%1000==0)
    if after:
        if not clock['last']<a<=b:raise Skip('subset_time')
    elif not clock['last']<a<=b<=clock['ask_end_ms']+30000:raise Skip('subset_time')
    low,high=clock['offset_range_ms']
    low,high=max(low,d-b),min(high,d+999-a+1000)
    if low>high or d<=clock['first_date']:raise Skip('subset_date')
    check(all(r[0] in indices for r in subset['rows']))
    check(all(not subset['raw'][j] for j in range(4) if j not in indices))
    prepare(primary['rows'])
    prepare(subset['rows'])
    link={r[1]:(r[0],r[2]) for r in primary['rows']}
    for i,k,u,*rest in subset['rows']:
        if link.get(k,(i,u))!=(i,u):raise Skip('order_binding_conflict')
    out=dict(primary,rows=[r for r in primary['rows'] if r[0] not in indices]+subset['rows'],
             raw=[(subset if i in indices else primary)['raw'][i] for i in range(4)])
    clock['offset_range_ms']=[low,high]
    clock['pages']+=1
    if after:
        clock.update(subset_after=stamp,subset_after_full=count==100)
    else:
        clock.update(subset_before=stamp,subset_before_full=count==100,subset_indices=indices,
                     own_end=clock['last'],last=b,group_span_ms=b-clock['ask_end_ms'])
    return out

def subset_confirm(t,extra,end):
    split=extra['split']
    if not split.get('after') or not extra.get('repeat') or not extra.get('bridge'):
        raise Skip('subset_incomplete')
    repeat=extra['repeat']
    check(len(repeat['rows'])<=repeat['pages'][0][2])
    inner=restrict_view(repeat,split['after'],split['indices'],t,True)
    a,b,d=t['subset_after']
    u=confirm_clock(t,repeat,end)
    if b>=u['repeat_start']-1000 or d>=u['repeat_date']:raise Skip('subset_outer_overlap')
    if d<=t['subset_before'][2]:raise Skip('subset_date')
    u.update(outer_after_full=u['repeat_full'],outer_repeat_start=u['repeat_start'],outer_repeat_date=u['repeat_date'],
             repeat_start=a,repeat_date=d,first_date=t['subset_before'][2],
             outer_first_date=t['first_date'],repeat_full=u['repeat_full'] or u['subset_after_full'])
    return u,inner

def get(db,sid,seq):
    record=db.execute('select start_ms,end_ms,packed from scan where sid=? and seq=? and kind="bids"',
                      (sid,seq)).fetchone()
    check(record)
    start,end,packed=record
    dec=zlib.decompressobj()
    payload=json.loads(dec.decompress(packed,2000000),object_pairs_hook=v.uniq)
    check(dec.eof and not dec.unused_data)
    extra=payload.get('wax_window')
    if extra is None:raise Skip('no_page_evidence')
    if extra.get('basis')!='focus_head_pair':raise Skip('no_single_head_proof')
    if len(extra['rows'])>extra['pages'][0][2]:raise Skip('head_count')
    if not db.execute("select 1 from scan where seq=? and sid=? and kind='asks'",(seq-3,sid)).fetchone():
        raise Skip('need_previous_material')
    frames,h=cue.material_hash(db,seq-1)
    pin=cue.Pin(seq-1,sid,frames[-1][3],h)
    check(frames[-1][1]==sid and pin.end<=start<=end)
    if pin.end-frames[0][2]>150000:raise Skip('nonadjacent')
    clock=timing(extra['pages'],pin.end,end,start)
    if 'refresh' in extra:
        import waxrefresh
        waxrefresh.clock(extra,clock,start)
    if 'scope' in extra:extra=dict(extra,scope_clock=dict(clock))
    if clock['head_full']:
        # Keep original primary evidence separate from both nested groups.
        extra=dict(extra,primary_cap=(extra.get('front100'),extra['rows'],extra['raw']))
    if 'split' in extra:
        z=extra['split']
        ix=z['indices']
        check(clock['head_full'] and len(extra['pages'])==2 and 0<len(ix)<4
              and all(type(i)is int for i in ix) and ix==waxwire.short(extra))
        clock['primary_counts']=[len({r[2] for r in extra['rows'] if r[0]==i}) for i in range(4)]
        clock['primary_raw']=extra['raw']
        extra=restrict_view(extra,z['before'],ix,clock)
    health(db,sid,frames[0][2],clock['last'])
    return pin,clock,prepare(extra['rows']),extra,end

class Track:
    """Session-local. Each new bid scan is consumed at most once. C/D never reselect."""
    def __init__(self,sid):
        self.sid=sid
        self.seq=0
        self.pins=[]
        self.binding={}
        self.identity={}
        self.seats=Seats()
        self.any_full=False
        self.locked=None
        self.return_anchors=[]
        self.b_books=None
        self.done=False
        self.dirty=False
        self.report=dict(format='wax_focus_by_7',format_checks=[],bracket_only=None,
            six_read_depth=None,same_order_stress_chain=None,same_order_stage_chain=None,
            same_order_diagnostic_only=True,midpoint_rounds=0,midpoint_stress_chain=None,midpoint_stage_chain=None,status='waiting',seen=0,skips={},steps=[],
            evidence='observed_price_pressure_only',expiry_known=False,actual_fees_verified=False,
            buyer_confirmation=0,confirmed_furnaces=0,actual_ev_usd=None,independent_rechecks=0,
            session=sid,substitutions=0,execution_verified=False,stage_chain=None,stress_chain=None,
            outputs=list(waxwire.NAMES),all_reports_are_replay=True,screen_sale_pct=6)
    def accept(self,db,seq):
        if self.done or seq<=self.seq:return False
        rep=self.report
        self.dirty=True
        rep['seen']+=1
        self.seq=seq
        rep['last_bid_seq']=seq
        self.pending_cap=None
        try:
            if self.locked and seq!=self.pins[-1].seq+3:raise Skip('missed_followup')
            self._step(db,seq)
        except (Skip,cue.Stop,ten.Incomplete,AssertionError,TypeError,ValueError,
                ArithmeticError,zlib.error,KeyError,IndexError) as exc:
            status=(str(exc) if isinstance(exc,Skip) else 'solver_limit' if isinstance(exc,ten.Incomplete)
                    else 'history_invalid')
            rep['skips'][status]=rep['skips'].get(status,0)+1
            rep['status']=status
            if rep.get('refresh',{}).get('seq')==seq:rep['refresh']['failure']=status
            if self.locked or isinstance(exc,ten.Incomplete):self.done=True
        # Only evaluate after the unmodified first-lock path, even for
        # head_limit_unknown. No cap result is fed back as an order or depth.
        # The legacy ceiling assumes a newly seen ID. It cannot exclude
        # a basket of ten retained IDs, even if one price has changed.
        if 'cut_lock' in rep or 'mix_lock' in rep:self.pending_cap=None
        if self.pending_cap is not None:
            import waxcap
            pin,cut,front,previous=self.pending_cap
            self.pending_cap=None
            try:
                record=waxcap.audit(front,previous,lambda:ten.material(db,pin,cut)[0])
            except (cue.Stop,Skip,ValueError,TypeError,KeyError,IndexError,
                    ArithmeticError,AssertionError,zlib.error,ten.Incomplete):
                record=dict(status='invalid_or_incomplete')
            record.update(bid_seq=seq,cut_ms=cut,proof_of_depth=False)
            rep['last_cap']=record
            if record.get('fourth_excluded_both'):
                rep['last_fourth_rejection']=record
            if self.locked:
                rep.setdefault('locked_cap_history',[]).append(record)
                if record.get('status')=='negative_bound_only':
                    # An exclusion is attached to this trial only. Never promote,
                    # reset B, re-lock, or call a model value a cash receipt.
                    for key in ('no_app','with_app'):
                        if record[key]['stressed_strict_excluded']:
                            rep.setdefault('exclusion',{}).setdefault(key,
                               dict(first_failed_bid_seq=seq,scope='first_page_stressed_strict',
                                    fourth_negative=record[key]['fourth_stress_excluded']))

        rep['closed']=self.done
        return True

    def _select(self,db,pin,t,pool,rows):
        return choose(pool,rows,time.perf_counter()+.8)

    def _step(self,db,seq):
        pin,t,rows,extra,end=get(db,self.sid,seq)
        if 'primary_cap' in extra:
            self.pending_cap=(pin,t['cut'],extra['primary_cap'],self.locked)
        raw=extra['raw']
        rep=self.report
        near=min(segments(rows),key=lambda trip:shortage(trip[2]))
        diag=dict(evidence(rows,near[0]),clock=t,raw=raw,bid_seq=seq)
        if 'split' not in extra:
            import waxroute
            diag['if_locked']=waxroute.primary(extra)
        rep['last_depth']=diag
        if 'closest_depth' not in rep or diag['missing_after']<rep['closest_depth']['missing_after']:
            rep['closest_depth']=diag
        if 'refresh' in extra:
            rep['refresh']=dict(seq=seq,raw_before=extra['refresh']['raw'],raw_new=raw,
                                raw_repeat=(extra.get('repeat') or {}).get('raw'),
                                accepted=False,anonymous_used=0)
            if self.locked is not None:raise Skip('refresh_not_followup')
            if extra['refresh'].get('wear_gap') is True:
                import waxrefresh
                rep['refresh'].update(waxrefresh.replay_gap(extra['refresh'],db,pin))
        if 'scope' in extra:
            import waxscope
            records=rep.setdefault('query_scope',[])
            if len(records)<3 or not extra['scope']['passive']:
                records.append(waxscope.audit(db,pin,extra['scope_clock'],end,extra,self.locked,seq))
        if 'format_pair' in extra:
            import waxby
            # Side channel only. The ordinary first head is still deficient.
            check(waxwire.short(extra) and 'split' not in extra)
            if len(rep['format_checks'])<3:
                rep['format_checks'].append(waxby.audit(db,pin,t,end,extra,self.locked,seq))
        if 'split' in extra:
            diag['basis']='two_nested_groups'
            rep['last_subset']=diag
            if shortage(near[2]):
                # Lack of a common wear may involve a full outer page.
                bound=any(len(b)<5 and i not in t['subset_indices'] for i,b in enumerate(near[2]))
                raise Skip('subset_limit_unknown' if bound or t['subset_before_full'] else 'subset_depth_short')
        if self.locked is None:
            if shortage(near[2]):raise Skip('head_limit_unknown' if t['head_full'] else 'depth_short')
            pool,_=ten.material(db,pin,t['cut'])
            # A 60 s scan cycle can contain updated items. Do not treat a
            # stream-only arrival with no price anchor as verified inventory.
            if extra.get('refresh',{}).get('mixed') is True:
                import waxarrival
                self.locked=waxarrival.lock(db,pin,pool,rows,rep)
            elif 'refresh' in extra:
                import waxcut
                self.locked=waxcut.live_select(db,pin,pool,rows,rep)
            else:
                self.locked=self._select(db,pin,t,pool,rows)
            if not self.locked:raise Skip('no_ten')
            self.cut=t['cut']
            self.x=sum(r.wear for r in self.locked)/10
            self.b_books=ladder(rows,self.x)
            self.cost=sum(r.cost for r in self.locked)
            self.g=sum(r.family==0 for r in self.locked)
            retained=sum(r.stable for r in self.locked)
            rep['first']=dict(bid_seq=seq,normalized=str(self.x),gallery=self.g,cs20=10-self.g,
                retained=retained,added=10-retained,face_mills=self.cost,
                min_observed_ms=min(self.cut-r.since for r in self.locked),
                min_price_age_ms=min(self.cut-r.quote_since for r in self.locked),
                tape_only=sum(r.source=='tape' for r in self.locked))
        # The first basket and its price are now fixed. A failed second
        # read closes the locked trial instead of selecting a different B.
        repeat=extra.get('repeat')
        if 'split' in extra:
            rep['evidence']='nested_groups_pressure_only'
            rep['bracket_only']=dict(single_response=False,stage=None,stress=None,
                                     same_order_stage=None,same_order_stress=None)
            t,repeat=subset_confirm(t,extra,end)
            health(db,self.sid,pin.end,t['last'])
        elif repeat:
            t=confirm_clock(t,repeat,end)
            health(db,self.sid,pin.end,t['last'])
        snapshot_lock=rep.get('mix_lock') or rep.get('cut_lock')
        if snapshot_lock:
            if 'split' in extra or not repeat or not extra.get('bridge'):
                raise Skip('cut_missing_primary_pair')
            frames,_=cue.material_hash(db,pin.seq)
            span=t['last']-frames[-1][2]
            snapshot_lock['spans_ms'].append(span)
            if not 0<span<=30000:raise Skip('cut_over_30s')
        if not self.pins:
            seen=ten.survived(db,pin,self.cut,t['last'],self.locked)
            same=seen['not_invalidated']
        else:
            if t['first_ms']-1000<=rep['steps'][-1]['clock']['last']:raise Skip('overlap')
            seen=waxhold.recheck(db,self.pins+[pin],self.cut,t['last'],self.locked)
            same=seen['reobserved_without_invalidation']
        # Catch impossible owner or product changes under the same order key.
        for i,k,u,_,_,_ in rows:
            if self.binding.setdefault(k,(i,u))!=(i,u):raise Skip('order_binding_conflict')
        self.pins.append(pin)
        books=ladder(rows,self.x)
        paired=[[len({(u,k) for _,u,k in y}&{(u,k) for _,u,k in b[:5]}),
                 len({u for _,u,k in y}&{u for _,u,k in b[:5]})] for y,b in zip(books,self.b_books)]
        step=dict(round='BCD'[len(self.pins)-1],clock=t,original=same,reasons=seen['causes'],
                  depth=evidence(rows,self.x),same_order_owner_and_same_owner=paired,
                  no_app=None,with_app=None)
        rep['steps'].append(step)
        if same<10:raise Skip('original_lost')
        if shortage(books):raise Skip('head_limit_unknown' if t['head_full'] else 'fixed_wear_depth_short')
        step['first_only']=calc(books,self.g,self.cost)
        if not repeat:raise Skip('no_second_head')
        if 'split' not in extra:check(len(repeat['rows'])<=repeat['pages'][0][2])
        second=prepare(repeat['rows'])
        for i,k,u,_,_,_ in second:
            if self.binding.setdefault(k,(i,u))!=(i,u):raise Skip('order_binding_conflict')
        agreed=match(extra['rows'],repeat['rows'])
        paired_rows=prepare(agreed)
        step.update(second_depth=evidence(second,self.x),repeat_raw=repeat['raw'],
                    repeated_depth=evidence(paired_rows,self.x))
        # Retain *all* orders until after the join. A buyer can have a
        # lower matching order even if their best order was withdrawn.
        verified=ladder(paired_rows,self.x)
        if 'bridge' in extra:
            step['midpoint']=midpoint(db,pin,t,extra['bridge'],self.locked,self.identity)
            if step['midpoint']['original_ok']<10:raise Skip('mid_original_unverified')
            rep['midpoint_rounds']+=1
            if rep['midpoint_rounds']==len(self.pins):
                self.any_full |= t['head_full'] or t['repeat_full']
                step['seats']=self.seats.read(extra['rows'],repeat['rows'],agreed,
                    self.x,self.g,self.cost,self.any_full)
                if len(self.pins)==3:rep['six_read_depth']=step['seats']['accounts']
        elif self.identity:raise Skip('mid_missing')
        if shortage(verified):
            # Only the response responsible for the short product can censor it.
            if 'split' in extra:
                short=[i for i,b in enumerate(verified) if len(b)<5]
                step['repeat_short_products']=short
                step['possibly_censored']=[i for i in short if
                    (t['subset_after_full'] if i in t['subset_indices'] else t['outer_after_full'])]
                raise Skip('repeat_limit_unknown' if step['possibly_censored'] else 'same_order_depth_short')
            raise Skip('repeat_limit_unknown' if t['repeat_full'] else 'same_order_depth_short')
        if 'refresh' in extra:
            import waxrefresh
            rep['refresh'].update(waxrefresh.compare(extra,self.x,db,pin,t))
            rep['refresh'].update(accepted=True,span_ms=snapshot_lock['spans_ms'][0])
        if 'cut_lock' in rep and len(self.pins)==1 and 'return_check' in extra:
            import waxreturn
            rep['return_check']=waxreturn.audit(db,pin,t,extra,end,self.locked,self.x,self.return_anchors)
            if rep['return_check']['status']=='binding_conflict':raise Skip('order_binding_conflict')
        if self.return_anchors:
            import waxreturn
            waxreturn.follow(rep['return_check'],self.return_anchors,self.seats,agreed)
        step.update(no_app=calc(verified,self.g,self.cost),with_app=calc(verified,self.g,self.cost,2))
        rep['status']=step['round']+'_observed'
        if len(self.pins)==3:
            self.done=True
            if rep['bracket_only'] is not None:
                # Split reads are never credited to single-head outcomes.
                rep['status']='D_bracket_only'
                if rep['midpoint_rounds']==3:
                    dest=rep['bracket_only']
                    dest['six_read_depth']=rep['six_read_depth']
                    rep['six_read_depth']=None
                    for tag,metric in [('stage','stage'),('stress','stress_line')]:
                        dest[tag]=all(x[k][metric] for x in rep['steps'] for k in ('first_only','no_app'))
                        same=[x['seats']['no_app'] for x in rep['steps']]
                        if all(same):dest['same_order_'+tag]=dest[tag] and all(m[metric] for m in same)
                return
            rep['stage_chain']=all(x[k]['stage'] for x in rep['steps'] for k in ('first_only','no_app'))
            rep['stress_chain']=all(x[k]['stress_line'] for x in rep['steps'] for k in ('first_only','no_app'))

            if rep['midpoint_rounds']==3:
                rep['midpoint_stage_chain']=rep['stage_chain']
                rep['midpoint_stress_chain']=rep['stress_chain']
                import waxcommon
                spans=[step['clock']['last']-cue.material_hash(db,p.seq)[0][-1][2]
                       for step,p in zip(rep['steps'],self.pins)]
                common=waxcommon.audit(self.seats,self.x,self.g,self.cost,spans)
                rep['common_exit']=common
                import waxroute
                rep['if_locked']=waxroute.six(self.seats,self.x,self.g,self.cost,spans)
                scenarios=[x['seats']['no_app'] for x in rep['steps']]
                if all(model is not None for model in scenarios):
                    # Retain the former, expanding-history metric as a separate
                    # control. D's intersection must also support B and C.
                    for tag,metric in [('stage','stage'),('stress','stress_line')]:
                        prefix=rep[tag+'_chain'] and all(m[metric] for m in scenarios)
                        rep['prefix_'+tag+'_chain']=prefix
                        if common[tag] is not None:
                            rep['same_order_'+tag+'_chain']=prefix and common[tag]

class DesktopTrack(Track):
    """Assign roles before choosing from the first named primary book."""
    def _select(self,db,pin,t,pool,rows):
        if 'subset_indices' in t:return super()._select(db,pin,t,pool,rows)
        if any(not r.stable for r in pool):
            import waxarrival
            return waxarrival.lock(db,pin,pool,rows,self.report,direct=True)
        import waxcut
        return waxcut.live_select(db,pin,pool,rows,self.report)


def persist(track):
    if not track.dirty:return
    folder=track.file.parent
    folder.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=folder,delete=False) as tmp:
        name=tmp.name
        try:json.dump(track.report,tmp,ensure_ascii=False,allow_nan=False,indent=2)
        except Exception:
            tmp.close()
            os.unlink(name)
            raise
    try:
        os.replace(name,track.file)
        track.dirty=False
    finally:
        if os.path.exists(name):os.unlink(name)

def advance(path,track,now):
    """Called by the existing replay worker only. Never contact a market."""
    if track is not None:persist(track)
    if not path.is_file():return track
    with cue.read(path) as db:
        row=db.execute('select sid,state,heartbeat_ms from session order by sid desc limit 1').fetchone()
        if not row:return track
        sid=row[0]
        if track is None or sid!=track.sid:
            # Do not replay old sessions when the desktop is opened.
            if row[1]!='running' or not 0<=now-row[2]<=12000:return track
            # Do not replay a previous legacy installation on desktop startup.
            first=db.execute("select packed from scan where sid=? and kind='bids' order by seq limit 1",
                             (sid,)).fetchone()
            if not first:return track
            if b'"focus_head_pair"' not in zlib.decompressobj().decompress(first[0],2000000):
                track=DesktopTrack(sid)
                track.done=True
                return track
            track=DesktopTrack(sid)
            # Each process writes a separate private relay. The session + seq
            # is the replay key, never the file name or the number of files.
            track.file=path.parent/'Reports'/('wax_focus_%s_%s.json'%(sid,time.time_ns()))
        if track.done:return track
        scans=db.execute("""select seq from scan where sid=? and kind='bids' and seq>?
           and end_ms<=? order by seq limit 8""",(sid,track.seq,now-12000)).fetchall()
        for (seq,) in scans:
            track.accept(db,seq)
            if track.done:break
    persist(track)
    return track
