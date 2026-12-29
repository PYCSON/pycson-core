"""One metered four-name recheck when the first page cannot name five buyers.
The preliminary response can only veto. No union, repair, or new C/D attempt.
"""
import waxwire, waxcut, waxreturn
from verify import check

EMPTY=('null','blank','missing')


def ticket(row):
    # Only a volatile scheduling hint. Collisions cannot grant depth.
    i,k,_,p,n,f,span,allow=waxreturn.key(row)
    return hash((i,k,p,n,f,span,allow))


def remember(info,traces):
    """Only an ordinary, complete double read can suggest a brief dropout."""
    if (len(traces)!=2 or not info['repeat'] or len(info['pages'])!=2 or
        any(k in info for k in ('scope','split','refresh','format_pair','return_check'))):
        return frozenset()
    for view in (info,info['repeat']):
        if waxwire.short(view) or view['pages'][0][2]>=100 or not all(p[1] for p in view['pages']):
            return frozenset()
    pair=set(map(waxreturn.key,traces[1]))
    common=[r for r in traces[0] if r[2] and waxreturn.key(r) in pair]
    if any(len({r[2] for r in common if r[0]==i})<5 for i in range(4)):return frozenset()
    # Journal already holds the remaining quantity. Recording filled in row
    # order allows replay to reject equal balances on different quantities.
    info['pair_filled']=[[r[6] for r in rows if r[2]] for rows in traces]
    return frozenset(map(ticket,common))


def envelope(rows,names):
    """Necessary only. Any eight retained slots come from B. Leave both
    remaining slots unrestricted, including unseen post-B tape arrivals.
    Relax ID, role, collision and family constraints outwards only.
    """
    import join
    xs=sorted(r[1] for item in rows if (r:=join.shape(item,names)))
    if len(xs)<8:return None
    return sum(xs[:8])/10,(sum(xs[-8:])+2)/10


def intersects(bounds,lo,hi):
    # Material endpoints are closed, whereas the order interval excludes hi.
    return bounds[0]<hi and lo<=bounds[1]


def wear_gaps(trace,prior):
    """Before self exclusion. No direct four-book solution may be displaced.
    Separate full-depth intervals from potentially recoverable gaps.
    """
    from itertools import pairwise
    import waxscope
    books=[waxscope.parse(j,waxscope.pack(j,[trace])[0]) for j in range(4)]
    ends=sorted({z for book in books for r in book.values() for z in r[-1]})
    # One-product recovery still requires exactly one blank and an adjacent
    # double-read hint. Verify the exact A binding from the journal later.
    hints=set()
    for i in range(4):
        missing=[r for r in trace if r[0]==i and not r[2]]
        if len(missing)==1 and ticket(missing[0]) in prior:hints.add(i)
    gaps={};full=[]
    for lo,hi in pairwise(ends):
        depth=[];blanks=[]
        for book in books:
            active=[r for r in book.values() if r[-1][0]<=lo<r[-1][1]]
            depth.append(len({r[0] for r in active if r[0]}))
            blanks.append(sum(r[1] in EMPTY for r in active))
        weak=frozenset(i for i,v in enumerate(depth) if v<5)
        if not weak:
            full.append((lo,hi))
            continue
        if any(depth[i]+blanks[i]<5 for i in weak):continue
        if len(weak)==1 and not weak<=hints:continue
        gaps[lo,hi]=weak
    return gaps,full


def request(feed,page):
    if not feed.scope_left or not 20<=len(page)<100 or feed.ask_start_ms is None:return False
    stamp=getattr(page,'stamp',None)
    if not stamp or not 0<stamp[1]-feed.ask_start_ms<=14000:return False
    a,b=feed.prev_prices,feed.cur_prices
    if not a or not b or len(b)<10:return False
    if not b.keys()-a.keys() and not any(a[k][:4]==r[:4] and a[k][4]>r[4] for k,r in b.items()):return False
    # Before self exclusion this is a request budget decision only.
    trace=[]
    view=waxwire.collect([],page,set(),scope=trace)
    short=waxwire.short(view)
    if not short and not any(r[3] in EMPTY for r in trace):return False
    if len(short)==1:
        focus=[r for r in trace if r[0]==short[0]]
        unknown=[r for r in focus if not r[2]]
        if (len({r[2] for r in focus if r[2]})!=4 or len(unknown)!=1 or
            unknown[0][3] not in EMPTY or ticket(unknown[0]) not in getattr(feed,'prior_pair',())):
            return False
    trace=[r for r in trace if r[2] or r[3] in EMPTY]
    mode='wear_gap'
    if short:weak=frozenset(short)
    else:
        weak,full=wear_gaps(trace,getattr(feed,'prior_pair',()))
        if full:
            # Use the same accepted float32 values as the stored asks.
            bounds=envelope(([name,k,cost,w,paint,seed,d] for k,(name,w,paint,seed,cost,d)
                             in b.items()),{r[0]:r[0] for r in b.values()})
            if not bounds or not weak:return False
            mode='reach_gap'
            if any(intersects(bounds,*band) for band in full):
                import waxtapeproof
                if not waxtapeproof.request(feed,stamp,full):return False
                mode='tape_gap'
    if not weak:return False
    if b.keys()-a.keys():
        import waxarrival
        probe=waxarrival.preflight(a,b,trace,weak)
    else:probe=waxcut.preflight(a,b,trace,weak)
    return mode if probe and not short else probe


def seal(data,alias):
    def pack(rows):
        return [waxreturn.seal(rows,i,alias) for i in range(4)]
    # The older journal never enabled single recovery. Keep that default.
    single=len(waxwire.short(dict(rows=[r for r in data['prior'] if r[2]])))==1
    flags={'single':True} if single else {}
    if data.get('wear_gap'):flags={'wear_gap':True}
    if data.get('tape_gap'):flags['tape_gap']=True
    if data.get('reach_gap'):flags['reach_gap']=True
    return dict(**flags,mixed=data.get('mixed',False),pages=data['pages'],raw=data['raw'],prior=pack(data['prior']),
                reads=[pack(rows) for rows in data['reads']])


def clock(info,t,begin):
    import waxscan as s
    q=info['refresh']
    check(len(q['pages'])==1 and not any(k in info for k in ('format_pair','split','scope','return_check')))
    own,stamp,n=q['pages'][0]
    check(own is False and type(n)is int and 20<=n<100 and len(q['prior'])==4)
    check(sum(map(len,q['prior']))<=n and sum(r.get('raw',0) for r in q['raw'])==n)
    check(type(stamp)is list and len(stamp)==3)
    a,b,d=stamp
    check(all(type(v)is int and v>0 for v in stamp) and d%1000==0)
    if not begin<=a<=b or a-1000<=t['ask_end_ms'] or b>=t['first_ms']-1000:
        raise s.Skip('refresh_overlap')
    lo,hi=t['offset_range_ms']
    lo,hi=max(lo,d-b),min(hi,d+1999-a)
    if lo>hi or d>=t['first_date']:raise s.Skip('refresh_bad_date')
    t.update(offset_range_ms=[lo,hi],refresh_first=a,pages=t['pages']+1)


def previous(db,pin,t,i,k,terms,x):
    """Reopen exactly the adjacent A pair. Prior evidence may only veto."""
    import cue, json, zlib, verify as v, waxscan as s
    frames,digest=cue.material_hash(db,pin.seq)
    check(digest==pin.key and frames[1][1]==pin.sid)
    _,_,start,end,_,_,blob=frames[1]
    dec=zlib.decompressobj()
    old=json.loads(dec.decompress(blob,2000000),object_pairs_hook=v.uniq)['wax_window']
    check(dec.eof and not dec.unused_data and old['basis']=='focus_head_pair')
    check(not any(a in old for a in ('scope','split','refresh','format_pair','return_check')))
    a=s.confirm_clock(s.timing(old['pages'],frames[0][3],end,start),old['repeat'],end)
    check(not a['head_full'] and not a['repeat_full'])
    lo,hi=a['offset_range_ms']
    low,high=t['offset_range_ms']
    if a['last']>=t['refresh_first']-1000 or max(lo,low)>min(hi,high):
        raise s.Skip('prior_clock_conflict')
    u,p,n,f,span,allow=terms
    check(len(old['pair_filled'])==2)
    for view,filled in zip((old,old['repeat']),old['pair_filled']):
        rows=view['rows']
        check(len(rows)==len(filled)<=view['pages'][0][2] and not waxwire.short(view))
        expected=[i,k,u,p,n-f,span,allow]
        if expected not in s.compatible(rows,x):raise s.Skip('prior_ticket_conflict')
        amount=filled[rows.index(expected)]
        if type(amount)is not int or amount!=f:raise s.Skip('prior_quantity_conflict')


def replay_gap(q,db=None,pin=None):
    """Use the independently journaled W0 to veto, including failed recovery."""
    import waxscan as s
    named=[];raw=[]
    for i,part in enumerate(q['prior']):
        raw.append(len({r[1] for r in part if r[1]}))
        named.extend([i,k,u,p,n-f,span,allow] for k,u,tag,p,n,f,span,allow in part if u)
    gaps=[(lo,hi,s.shortage(b)) for lo,hi,b in s.segments(s.prepare(named))]
    missing=min(n for _,_,n in gaps)
    if q.get('tape_gap') is True:
        import waxtapeproof
        return dict(before_wear=raw,no_common_wear=missing>0,min_joint_missing=missing,
                    **waxtapeproof.replay(db,pin,q,gaps))
    if q.get('reach_gap') is True:
        import cue,join
        frames,tag=cue.material_hash(db,pin.seq)
        check(tag==pin.key)
        snapshot=join.read_frame('asks',*frames[2][5:7])
        bounds=envelope(snapshot.values(),dict(db.execute('select n,name from instrument')))
        if not bounds:raise s.Skip('refresh_bound_unknown')
        local=min((n for lo,hi,n in gaps if intersects(bounds,lo,hi)),default=None)
        if local is None:raise s.Skip('refresh_bound_unknown')
        if not local:raise s.Skip('refresh_direct_available')
        return dict(before_wear=raw,no_common_wear=missing>0,min_joint_missing=missing,
                    material_outer=list(map(str,bounds)),free_slots=2,
                    min_missing_in_outer=local)
    if not missing:raise s.Skip('refresh_direct_available')
    return dict(before_wear=raw,no_common_wear=True,min_joint_missing=missing)


def compare(info,x,db=None,pin=None,t=None):
    """On the frozen wear, require five exact tickets per product in BOTH
    complete responses. The preliminary page must contain the same terms."""
    import waxscan as s
    q=info['refresh']
    check(len(q['reads'])==2 and all(len(r)==4 for r in q['reads']))
    prior=[];common=[];gained=[];remaining=[];single=q.get("single",False)
    check(type(single)is bool)
    wear_gap=q.get('wear_gap',False)
    check(type(wear_gap)is bool)
    if wear_gap:
        # At the actual locked wear, the short products can differ from
        # those in another interval. Recompute rather than trust the hint.
        check(not single)
        single=sum(len({v[0] for v in waxreturn.read(part,i,x)[0].values()})<5
                   for i,part in enumerate(q['prior']))==1
    for i in range(4):
        before,hidden=waxreturn.read(q['prior'][i],i,x)
        blank={k for k,u,tag,*rest in q['prior'][i] if u is None and tag in EMPTY}
        left,_=waxreturn.read(q['reads'][0][i],i,x,info['rows'])
        right,_=waxreturn.read(q['reads'][1][i],i,x,info['repeat']['rows'])
        if any(len({book[k][0] for book in (before,left,right) if k in book})>1
               for k in before.keys()|left.keys()|right.keys()):
            raise s.Skip('refresh_binding_conflict')
        # Require equality across all actually used orders, not just the
        # five cheapest to validate. Do not let a new high bid inflate EV.
        if not left==right:raise s.Skip('refresh_pair_changed')
        for k,r in left.items():
            if before.get(k)==r:continue
            if k not in blank or hidden.get(k)!=r[1:]:raise s.Skip('refresh_not_same_terms')
        known={v[0] for v in before.values()}
        accounts={v[0] for v in left.values()}
        prior.append(len(known));common.append(len(accounts));gained.append(len(accounts-known))
        if single and len(known)<5:
            # A single blank must explain exactly the additional fifth owner.
            if (len(known)!=4 or len(blank)!=1 or len(accounts)!=5 or not known<accounts
                or not before.items()<=left.items()):
                raise s.Skip('refresh_fifth_short')
            k=next(iter(blank))
            if k not in left or left[k][0] in known:raise s.Skip('refresh_fifth_short')
            previous(db,pin,t,i,k,left[k],x)
        remaining.extend(r[2]-r[3] for r in left.values())
    weak=[i for i,v in enumerate(prior) if v<5]
    if min(common)<5 or not weak or single!=(len(weak)==1):raise s.Skip('refresh_depth_short')
    return dict(before=prior,independent_pair=common,newly_visible=gained,
                min_remaining=min(remaining),anonymous_used=0,
                **(dict(returned_fifth=weak[0],prior_checks=2) if single else {}))
