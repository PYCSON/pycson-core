"""One metered four-name recheck when the first page cannot name five buyers.
The preliminary response can only veto. No union, repair, or new C/D attempt.
"""
import waxwire, waxcut, waxreturn
from verify import check

EMPTY=('null','blank','missing')


def request(feed,page):
    if not feed.scope_left or not 20<=len(page)<100 or feed.ask_start_ms is None:return False
    stamp=getattr(page,'stamp',None)
    if not stamp or not 0<stamp[1]-feed.ask_start_ms<=14000:return False
    a,b=feed.prev_prices,feed.cur_prices
    if not a or not b or len(b)<10:return False
    if not b.keys()-a.keys() and not any(a[k][:4]==r[:4] and a[k][4]>r[4] for k,r in b.items()):return False
    # Even including the user's own orders, at least two products cannot
    # supply five accounts. Only missing/empty owner fields could close gaps.
    trace=[]
    view=waxwire.collect([],page,set(),scope=trace)
    short=waxwire.short(view)
    if len(short)<2:return False
    trace=[r for r in trace if r[2] or r[3] in EMPTY]
    if b.keys()-a.keys():
        import waxarrival
        return waxarrival.preflight(a,b,trace,frozenset(short))
    return waxcut.preflight(a,b,trace,frozenset(short))


def seal(data,alias):
    def pack(rows):
        return [waxreturn.seal(rows,i,alias) for i in range(4)]
    return dict(mixed=data.get('mixed',False),pages=data['pages'],raw=data['raw'],prior=pack(data['prior']),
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


def compare(info,x):
    """On the frozen wear, require five exact tickets per product in BOTH
    complete responses. The preliminary page must contain the same terms."""
    import waxscan as s
    q=info['refresh']
    check(len(q['reads'])==2 and all(len(r)==4 for r in q['reads']))
    prior=[];common=[];gained=[];remaining=[]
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
        remaining.extend(r[2]-r[3] for r in left.values())
    if min(common)<5 or sum(v<5 for v in prior)<2:raise s.Skip('refresh_depth_short')
    return dict(before=prior,independent_pair=common,newly_visible=gained,
                min_remaining=min(remaining),anonymous_used=0)
