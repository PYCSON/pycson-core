"""A single foreground B request may continue to C and D, never a previous B."""
import time
import accountcheck, cue, exposure, identity, paired, ready, source8, ten
from verify import check

# Budget after B for a new or reduced quote; reserve the rest for both passes.
FILL_MS=4000


def release(s,reply,fixed):
    """Freeze all evidence before navigation, including the original octet."""
    pin=s.pin
    with cue.read(s.path) as db:
        frames,key=cue.material_hash(db,pin.seq)
        check(key==pin.key)
    start=frames[2][2]
    s.deadline=start+30000
    latest=s.deadline-ready.B_MIN-400
    limit=min(pin.end+FILL_MS,latest)
    trace=s.gate['before_pages']=dict(scan_ms=pin.end-start,min_b_sleeps_ms=ready.B_MIN,
        read_only=True,extended_clock=True,probes=0,selection='B1',replacement_allowed=False)
    def stop(reason):
        trace.update(status=reason,elapsed_ms=s.now()-start)
        s.state='skipped'
        s.record('skip',dict(material_end=pin.end,gate=s.gate,exit_pages=0))
        return dict(ok=True,skip=True)
    sentinel=object()
    last=sentinel
    while True:
        cut=s.now()
        if cut>latest:return stop('no_time_for_pair')
        with cue.read(s.path) as db:
            s._live(db)
            if not ready.continuous(db,pin,cut):return stop('feed_gap')
            mark=db.execute('select max(seq) from tape where sid=? and ms between ? and ?',
                (pin.sid,frames[0][3],cut)).fetchone()[0]
            if mark!=last:
                last=mark
                if ten.losses(db,pin,pin.end,cut,s.prelocked8):
                    s.admission['lost_before_pages']=True
                    return stop('no_fit_in_time')
                lots,counts=ten.material(db,pin,cut,supplements=True)
                trace.update(probes=trace['probes']+1,distinct=counts['distinct_buckets'],
                             retained=counts['retained_buckets'],repriced=sum(r.cut_mills>0 for r in lots))
                f=fixed(s.prelocked8,lots,cut+1)
                deadline=time.perf_counter()+.22
                lo,hi=exposure.b.bounds(exposure.PR)
                try:
                    found=any(f.minimum(g,lo,hi,deadline) for g in range(1,10))
                except ten.Incomplete:
                    return stop('wear_search_incomplete')
                if found:
                    now=s.now()
                    if now>latest:return stop('no_time_for_pair')
                    s.pool=tuple(lots),counts
                    s.release=now
                    s.origin=cut
                    s.admission.update(route='fixed_chain',release_ms=now,cut_ms=cut)
                    trace.update(status='ready',prefix_lag_ms=cut-pin.end,
                        released_after_scan_ms=now-start,remaining_ms=s.deadline-now)
                    return dict(reply,released=now,until=s.deadline)
        now=s.now()
        if now>=limit:
            if now>latest:return stop('no_time_for_pair')
            # Only the original B-only diagnostic remains. No C/D upgrade from
            # this route, even if two items subsequently appear during B.
            s.follow=False
            s.admission.update(route='depth_only',release_ms=now)
            del s.gate['before_pages']
            return dict(reply,released=now,until=s.deadline)
        s.sleep(min(200,limit-now)/1000)


def complete_read(r):
    return (r.get('supply_mode') and r['audit'].get('supply_pages')==[True]*4 and
            r['audit']['order_clock']['status']=='bounded')


def book_at_first(r,links):
    bad=paired.conflicts(r)
    bad |= accountcheck.collisions([r],links,bad)
    return paired.freeze(r,bad,source8.complete)


def verify_books(rounds,locked):
    """Same actual buyer keys across B1/B2. Shop aliases can only merge seats."""
    links=identity.Links(rounds)
    bad=paired.conflicts(*rounds)
    bad |= accountcheck.collisions(rounds,links,bad)
    x=sum(r.wear for r in locked)/10
    g=sum(r.family==0 for r in locked)
    cost=sum(r.cost for r in locked)
    rows=[]
    for r in rounds:
        if not complete_read(r):
            return dict(status='unverified_fields')
        rows.append(next(book for a,b,book in paired.freeze(r,bad,source8.complete) if a<=x<b))
    # Intersect by account before applying the combined shop graph. A different
    # account using the same shop cannot provide evidence of recurrence.
    both=[{r['user'] for r,m in a}&{r['user'] for r,m in b} for a,b in zip(*rows[:2],strict=True)]
    reads=[]
    for i,book in enumerate(rows):
        now=links.reduce(book)
        allowed=links.reduce([[(r,m) for r,m in group if r['user'] in keys]
                              for group,keys in zip(book,both,strict=True)]) if i<2 else now
        price=ten.rate(allowed,g,cost)
        reads.append(dict(label=('B1','B2','C','D')[i],current=list(map(len,now)),
                          used=list(map(len,allowed)),pressure=price[0] if price else None))
    status='stage'
    if any(min(d['used'])<5 for d in reads):status='buyer_gap'
    elif not all(d['pressure'] and d['pressure']['pressure_stage'] for d in reads):status='below_stage'
    import gap8
    activity=gap8.measure(rounds,links.reduce(rows[-2]),rows[-1],links,bad)
    return dict(status=status,reads=reads,locked_mills=cost,gap_activity=activity,
                stress=all(bool(d['pressure'] and d['pressure']['pressure_line_stress']) for d in reads),
                execution_verified=False)
