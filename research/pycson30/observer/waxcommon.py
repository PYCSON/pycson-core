"""Revalue a fixed basket against the tickets present at all six endpoints.

Only the two reads of the SAME round are paired for pricing. A later price
cannot repair B. The final intersection is a retrospective diagnostic only.
"""
from verify import check


def audit(seats,x,g,cost,spans,*,locked=False):
    import waxscan as s
    check(len(seats.views)==len(spans)==3)
    keys={k for k in seats.live if not locked or k[-1] is True}
    anchor=seats.anchor
    if locked:
        anchor=s.ranked([r for r in seats.views[0][0] if r[6] is True])
    original={s.seatkey(r):r[3] for b in anchor for r in b[:5]}
    check(locked or len(original)==20)
    counts=lambda pool:[len({k[2] for k in pool if k[0]==i}) for i in range(4)]
    depth=counts(keys)
    retained=keys & original.keys()
    out=dict(basis='same_six_observed_tickets',selection=False,accounts=depth,
             b_top5_retained=counts(retained),spans_ms=spans,head_full=seats.full_seen,
             stage=None,strict=None,stress=None,observed_only=True)
    if not all(0<v<=30000 for v in spans):
        return dict(out,status='outside_joint_30s')
    if min(depth)<5:
        return dict(out,status='page_limit_unknown' if seats.full_seen else 'common_depth_short')
    # Each product is an alternative output, not another simultaneous unit.
    # Never pool duplicate orders to establish two accounts.
    out['min_remaining']=min(seats.live[k] for k in keys)
    above=set(retained)
    checks=[]
    for j,views in enumerate(seats.views):
        for label,rows in zip(('first','repeat','pair'),views):
            kept=[r for r in rows if s.seatkey(r) in keys]
            check(len(kept)==len(keys))
            above.intersection_update(s.seatkey(r) for r in kept
                                      if s.seatkey(r) in original and r[3]>=original[s.seatkey(r)])
            books=s.ladder(s.prepare(kept),x)
            check(list(map(len,books))==depth)
            model=s.calc(books,g,cost,price_bounds=True)
            checks.append(dict(view='BCD'[j]+'_'+label,**model))
    out['b_top5_at_price']=counts(above)
    out['checks']=checks
    out['status']='revalued'
    for label,field in [('stage','stage'),('strict','line'),('stress','stress_line')]:
        out[label]=all(m[field] for m in checks)
        # An actual read is an upper bound on any subset of the captured
        # common tickets. Do not use cross-read minima or concentration to
        # claim an economic exclusion for a particular instant.
        out[label+'_price_veto']=next((m['view'] for m in checks
            if not m['view'].endswith('_pair') and label in m['price_misses']),None)
    return out
