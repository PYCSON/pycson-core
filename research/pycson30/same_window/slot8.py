"""Schedule an already approved B-only repeat. No price, evidence or sample changes."""
import birthwindow
import paired
import ready

MAX_EXTRA_MS=1000


def plan(first,release,after,now,deadline):
    stamps=first['stamps']
    lo,hi=paired.offset(stamps)
    if lo>hi:return dict(reason='clock_conflict',extra_wait_ms=0)
    request=stamps[0][0]
    stop=first['stop']
    if not deadline-30000<=release<=request<stop<=deadline:
        return dict(reason='bad_budget_origin',extra_wait_ms=0)
    pace=ready.schedule(deadline-30000,release,request,stop,now)
    base=max(after,now)
    room=deadline-base-pace['second_reserve_ms']
    # The second pass can only narrow the offset interval, or invalidate it.
    # Never use the projected interval to classify an actual order.
    start=stop+hi+1
    def slots(t):
        return birthwindow.opportunities((start,t+lo-1))['whole_seconds']
    target=((start+999)//1000+1)*1000-lo
    need=max(0,target-base)
    if not need:reason='already_covered'
    elif need>MAX_EXTRA_MS:reason='wait_cap'
    elif need>room:reason='insufficient_budget'
    else:reason='align_second'
    wait=need if reason=='align_second' else 0
    return dict(reason=reason,extra_wait_ms=wait,reserved_ms=pace['second_reserve_ms'],
                remaining_margin_ms=room-wait,projected_before=slots(base),
                projected_after=slots(base+wait),estimate_only=True)


def apply(session,reply):
    first=session.left
    # Without a second-resolution signal there is no reason to wait longer.
    if not (any(r['created'][1]=='s' for p in first['pages'] for r,m in paired.by_order(p)) or
            any(t and t[0] is not None and t[1]==t[0]+999
                for page in first.get('changes') or [] for t in page.values())):
        return reply
    now=session.now()
    result=plan(first,session.admission['release_ms'],session.after,now,session.frozen8['deadline'])
    session.waiting_source[1]['repeat8']['second_timing']=result
    if result['extra_wait_ms']:
        session.after=max(session.after,now)+result['extra_wait_ms']
        return dict(reply,after=session.after)
    return reply
