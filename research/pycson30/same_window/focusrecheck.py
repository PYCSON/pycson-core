"""Use prior IDs, never prior quotes. One fresh availability call starts the clock."""
from verify import check
import join


def slow(span_ms,calls):
    # An eight-request full round spends at least 28 s waiting. If the
    # observed non-wait cost averages 250 ms, there is no spare time.
    return 4<=calls<=12 and span_ms-4000*(calls-1)>=250*calls


def step(previous,now,epoch):
    if previous is None:return 0
    index,started,old_epoch=previous
    if not (0<=index<3 and old_epoch==epoch and 0<now-started<150):return 0
    return index+1


def provenance(old,new,prev_step,trace,arrivals,prior_ms):
    index,stamp=trace
    check(type(index) is int and 1<=index<=3 and index==prev_step+1)
    check(type(stamp) is int and stamp==prior_ms and 8<=len(old)<=150)
    added=set(arrivals.get('accepted',[]))
    common=old.keys()&new.keys()
    check(new.keys()-old.keys()==added and len(added)==len(arrivals.get('accepted',[])))
    check(all(old[k][0]==new[k][0] for k in common))
    return dict(step=index,previous_ids=len(old),returned=len(common),
                missing=len(old)-len(common),fresh_ids=len(added),full_discovery=False)


def audit(db,frames,prev,route):
    a,prior,b=frames
    counts=dict(db.execute('select seq,calls from scan where seq between ? and ?',(a[0],b[0])))
    calls=counts[a[0]]+counts[prior[0]]
    span=prior[3]-a[2]
    check(route.get('require_close') is True and prev.get('require_close') is True
          and 'first_groups' not in route and 'first_groups' not in prev)
    check(counts[b[0]]==1 and slow(span,calls))
    old=join.read_frame('asks',a[5],a[6])
    new=join.read_frame('asks',b[5],b[6])
    summary=provenance(old,new,prev.get('recheck',[0])[0],route['recheck'],
                       route.get('arrivals',{}),a[2])
    if summary['fresh_ids']:
        # A stream hint can only request a lookup. Require a matching local
        # new event strictly between material reads, even in replay.
        seen=set(db.execute("""select lower(hex(item)),n from tape
            where sid=? and ms>? and ms<? and kind='new'""",(b[1],a[3],b[2])))
        check(all((k,new[k][0]) in seen for k in new.keys()-old.keys()))
    return dict(summary,prior_span_ms=span,prior_calls=calls)
