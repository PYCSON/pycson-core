"""A deficient prior order is a question, never a buyer or a price at B."""
import json, zlib
import cue, ten, waxwire, waxscope, verify as v
from verify import check


def hint(view,trace):
    short=waxwire.short(view)
    if len(short)!=1 or len(view['pages'])!=2 or view['pages'][0][2]>=100:return None
    i=short[0]
    if len({u for j,k,u,*_ in view['rows'] if i==j})!=4:return None
    if waxscope.target(trace,short)!=i:return None
    return i


def trigger(feed,i,first,second,repeat,targets):
    if i is None or not feed.scope_left or not targets or len(targets)<10:return False
    a,b=feed.prev_prices,feed.cur_prices
    if not a or not b or b.keys()-a.keys():return False
    if not any(a[k][:4]==r[:4] and a[k][4]>r[4] for k,r in b.items()):return False
    stamp=repeat['pages'][0][1]
    if not stamp or feed.ask_start_ms is None:return False
    if not 0<stamp[1]-feed.ask_start_ms<=26000:return False
    # No diagnostic call when the primary pair has already lost depth.
    common=set(map(key,first)) & set(map(key,second))
    if not all(len({u for j,k,u,*_ in common if j==p and u})>=5 for p in range(4)):return False
    # No unknown rows in the bound. No old prices fund a new candidate.
    import waxcut
    return waxcut.preflight(a,b,[r for r in first if r[2] and key(r) in common],None)


def key(row):
    i,k,u,tag,p,n,f,span,allow=row
    return i,k,u,p,n,f,None if span is None else tuple(span),allow


def seal(rows,i,alias):
    # Preserve amount AND filled. Only session-local aliases reach the journal.
    return [[alias('order',str(k)).hex(),alias('buyer',u).hex() if u else None,
             tag,p,n,f,span,allow] for j,k,u,tag,p,n,f,span,allow in rows if j==i]


def read(rows,i,x,raw=None):
    import waxscan as s
    check(type(rows)is list and len(rows)<=100)
    named=[];hidden={};seen=set()
    for k,u,tag,p,n,f,span,allow in rows:
        check(v.alias(k) and k not in seen and type(n)is type(f)is int and 0<=f<n<=250)
        seen.add(k)
        if u is None:
            if tag in waxscope.DEFECT:hidden[k]=(p,n,f,span,allow)
            continue
        check(tag=='uuid' and v.alias(u))
        named.append([i,k,u,p,n-f,span,allow])
    if raw is not None:check(named==[r for r in raw if r[0]==i])
    good={r[1] for r in s.compatible(named,x)}
    return {k:(u,p,n,f,span,allow) for k,u,tag,p,n,f,span,allow in rows if k in good},hidden


def audit(db,pin,t,extra,end,locked,x,anchors):
    """B first/repeat stand alone. Do not alter depth, costs or the primary clock."""
    import waxscan as s
    tail=extra['return_check']
    out=dict(status='unknown',added_buyers=0,used_for_selection=False)
    try:
        i=tail['index']
        check(type(i)is int and 0<=i<4 and len(tail['pages'])==1)
        out['product']=i
        frames,_=cue.material_hash(db,pin.seq)
        _,_,start,finish,_,_,blob=frames[1]
        dec=zlib.decompressobj()
        old=json.loads(dec.decompress(blob,2000000),object_pairs_hook=v.uniq)['wax_window']
        check(dec.eof and not dec.unused_data and old['basis']=='focus_head_pair')
        check(old['return_hint']['index']==i and waxwire.short(old)==[i])
        s.timing(old['pages'],frames[0][3],finish,start)
        own,stamp,count=tail['pages'][0]
        if stamp is None:raise s.Skip('missing_tail_clock')
        a,b,d=stamp
        check(own is False and type(count)is int and len(tail['single'])<=count<=100)
        check(all(type(z)is int and z>0 for z in stamp) and d%1000==0)
        out['span_ms']=b-frames[-1][2]
        if not 0<out['span_ms']<=30000:raise s.Skip('tail_over_30s')
        lo,hi=t['offset_range_ms']
        if t["last"]>=a-1000:raise s.Skip('tail_cache_overlap')
        if not a<=b<=end+1 or d<=t['repeat_date'] or max(lo,d-b)>min(hi,d+1999-a):
            raise s.Skip('tail_clock_mismatch')
        s.health(db,pin.sid,pin.end,b)
        if ten.survived(db,pin,t['cut'],b,locked)['not_invalidated']!=10:
            raise s.Skip('lost_before_tail')
        prior,unknown=read(old['return_hint']['rows'],i,x,old['rows'])
        first,_=read(tail['first'],i,x,extra['rows'])
        repeat,_=read(tail['second'],i,x,extra['repeat']['rows'])
        single,_=read(tail['single'],i,x)
        accounts=lambda rows:{r[0] for r in rows.values()}
        if any(len({book[k][0] for book in (prior,first,repeat,single) if k in book})>1
               for k in set(prior)|set(first)|set(repeat)|set(single)):raise s.Skip('binding_conflict')
        same={k:r for k,r in first.items() if repeat.get(k)==single.get(k)==r}
        held={k:r for k,r in same.items() if prior.get(k)==r}
        recovered={k:r for k,r in same.items() if unknown.get(k)==r[1:] and r[0] not in accounts(prior)}
        # Require a genuinely new fifth among the best five unique accounts.
        # Ties on the boundary are reported separately, never broken by aliases.
        tied=False
        top,hit=held,recovered
        for view in (first,repeat,single):
            best={}
            for r in view.values():best[r[0]]=max(best.get(r[0],0),r[1])
            cutoff=sorted(best.values(),reverse=True)[4] if len(best)>=5 else None
            top={k:r for k,r in top.items() if cutoff and r[1]>=cutoff and r[1]==best[r[0]]}
            hit={k:r for k,r in hit.items() if cutoff and r[1]>=cutoff and r[1]==best[r[0]]}
            if cutoff and sum(p>=cutoff for p in best.values())>5:tied=True
        out.update(depth=[len(accounts(m)) for m in (prior,first,repeat,single)],
                   identical_accounts=len(accounts(same)),prior_accounts_held=len(accounts(top)),
                   defect_accounts=len(accounts(hit)),min_remaining=min((r[2]-r[3] for r in hit.values()),default=None))
        out['status']='not_reproduced'
        if len(accounts(prior))==len(accounts(top))==4 and hit:
            out['status']='boundary_tie' if tied else 'fifth_in_both_and_single'
            if not tied:
                # All qualifying tickets, including ties within this single account.
                anchors.extend((s.seatkey(r),r[3]) for r in extra['rows'] if r[1] in hit)
                out['continuity']=[]
    except s.Skip as exc:out['status']=str(exc)
    except (ValueError,KeyError,TypeError,ArithmeticError,AssertionError,IndexError,cue.Stop,zlib.error):
        out['status']='invalid_evidence'
    return out


def follow(report,anchors,seats,agreed):
    # One account can replace a ticket. Track both facts independently.
    # Once a ticket or its price floor disappears it never rejoins this chain.
    import waxscan as s
    prices={s.seatkey(r):r[3] for r in agreed}
    chain=report['continuity']
    keys=[k for k,p in anchors if k in seats.live]
    i,_,u,*_=anchors[0][0]
    keep=[k for k,p in anchors if p is not None and k in seats.live and prices[k]>=p]
    chain.append(dict(round='BCD'[len(chain)],account=(i,u) in seats.owners,
                      same_ticket=bool(keys),min_remaining=max((seats.live[k] for k in keys),default=None),
                      one_unit_at_B=bool(keep)))
    anchors[:]=[(k,p if k in keep else None) for k,p in anchors]
