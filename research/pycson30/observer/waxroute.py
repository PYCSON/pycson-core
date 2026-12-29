"""Conditional trade-locked listing pressure. No inventory assumption or IO."""
from itertools import pairwise
import bands
from verify import check


def primary(info):
    """Best possible shared wear on one page. Unknowns can only weaken a veto."""
    import waxscan as s
    eligible=[r for r in info['rows'] if r[6] is True]
    named=s.prepare(eligible)
    unknown=[]
    spans=info.get('locked_unidentified')
    if spans is not None:
        check(type(spans)is list and len(spans)+len(info['rows'])<=info['pages'][0][2])
        for i,span in spans:
            check(type(i)is int and 0<=i<4)
            try:
                interval=s.BASE if span is None else bands.intersection(['wear',span],s.TRANS[i],s.BASE)
            except ValueError:
                continue  # same rejected wear conditions as the named screen
            if interval:unknown.append((i,interval))
    ends=set(s.BASE)
    for r in named:ends.update(r[4])
    for i,interval in unknown:ends.update(interval)
    best=None
    gap=20
    for lo,hi in pairwise(sorted(ends)):
        counts=list(map(len,s.ladder(named,lo)))
        extra=[0]*4
        for i,(a,b) in unknown:
            if a<=lo<b:extra[i]+=1
        deficit=sum(max(0,5-n) for n in counts)
        gap=min(gap,sum(max(0,5-n-m) for n,m in zip(counts,extra)))
        if best is None or deficit<best['missing']:
            best=dict(accounts=counts,missing=deficit,normalized=str(lo))
    full=info['pages'][0][2]==100
    return dict(best,scope='eligible_first_page_only',full=full,
                identified_orders=len(eligible),unidentified_orders=None if spans is None else len(spans),
                unavoidable_missing=None if spans is None or full else gap,
                anonymous_used=0,selection=False)


def six(seats,x,g,cost,spans):
    """Hold the ordinary B basket fixed. No promotion to a real sale."""
    import waxscan as s, waxcommon
    out=waxcommon.audit(seats,x,g,cost,spans,locked=True)
    out.update(allow_required=True,actual_lock_unknown=True,fees_verified=False,
               deposit_verified=False,delivery_verified=False,anonymous_used=0,
               chain_stress=None,chain_strict=None,chain_stage=None)
    if out['status']=='outside_joint_30s':return out
    # Filter BEFORE choosing each owner's best bid. A weaker order from
    # that owner can remain eligible even if the best one does not.
    prefix=None
    rounds=[]
    for j,views in enumerate(seats.views):
        parts={}
        for label,rows in zip(('first','repeat','pair'),views,strict=True):
            permitted=[r for r in rows if r[6] is True]
            book=s.ladder(s.prepare(permitted),x)
            parts[label]=dict(accounts=list(map(len,book)),model=s.calc(book,g,cost))
        now={s.seatkey(r) for r in permitted}
        prefix=now if prefix is None else prefix & now
        held=[r for r in permitted if s.seatkey(r) in prefix]
        parts['prefix']=s.calc(s.ladder(s.prepare(held),x),g,cost)
        rounds.append(dict(round='BCD'[j],**parts))
    out['rounds']=rounds
    if out['status']=='revalued':
        for label,key in [('stage','stage'),('strict','line'),('stress','stress_line')]:
            out['chain_'+label]=out[label] and all(
                r['prefix'][key] and all(r[v]['model'][key] for v in ('first','repeat','pair'))
                for r in rounds)
    return out
