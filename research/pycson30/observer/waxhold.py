"""Finite opt-in B/C/D observation. Only the original B selection can advance."""
from collections import Counter
import struct
import cue, join, ten
from verify import check, number


def recheck(db, pins, cut, last, locked):
    """Repeat *all* prior pins and post-cut events. A gap never becomes a sale.
    A late event cannot quietly rescue a re-listed ID. Never reprice downward.
    """
    initial=pins[0]
    check(len(locked)==len({r.key for r in locked})==len({r.bucket for r in locked})==10)
    check(2<=len(pins)<=3 and initial.end<=cut<pins[-1].end<=last<=pins[-1].end+30000)
    source={r.key:r for r in locked}
    rows,_=ten.material(db,initial,cut)
    before={r.key:r for r in rows}
    why={k:'late_correction' for k,r in source.items() if before.get(k)!=r}
    names=dict(db.execute('select n,name from instrument'))
    paint={k:r.paint for k,r in source.items()}
    seed={k:r.seed for k,r in source.items()}
    def changed(tags,k,val):
        if val is None:return False
        if tags[k] is None:tags[k]=val
        return tags[k]!=val
    for i,pin in enumerate(pins[1:],1):
        check(pin.sid==initial.sid and pin.seq==initial.seq+2*i)
        frames,h=cue.material_hash(db,pin.seq)
        check(h==pin.key and frames[-1][3]==pin.end and frames[-1][1]==pin.sid)
        asks=join.read_frame('asks',*frames[-1][5:7])
        for k,r in source.items():
            if k in why:continue
            item=asks.get(k)
            if item is None:why[k]='not_reobserved'
            elif item[0]!=r.n or item[6] not in join.TRADE:why[k]='item_or_delivery'
            elif item[2]>r.cost:why[k]='price_rose'
            elif join.shape(item,names)!=(r.family,r.wear,*r.bucket):why[k]='wear_or_title'
            elif changed(paint,k,item[4]) or changed(seed,k,item[5]):why[k]='paint_or_seed'
            elif ((paint[k] is not None and item[4] is None) or
                  (seed[k] is not None and item[5] is None)):why[k]='identity_incomplete'
    # Include the full path, even rises and withdrawals between two equal books.
    events=db.execute('SELECT ms,lower(hex(item)),n,kind,mills,wear,delivery,paint FROM tape '
        'WHERE sid=? AND ms>? AND ms<=? ORDER BY ms,seq LIMIT 20001',(initial.sid,cut,last)).fetchall()
    if len(events)>20000:raise cue.Stop('事件过多，未核实原十件。')
    for t,k,n,kind,cost,wear,delivery,code in events:
        if k in why or k not in source:continue
        r=source[k]
        if kind!='update':why[k]='withdrawn_or_relisted'
        elif n!=r.n or not number(cost) or delivery not in join.TRADE:why[k]='item_or_delivery'
        elif cost>r.cost:why[k]='price_rose'
        elif wear is not None and struct.pack('f',wear)!=r.bucket[1]:why[k]='wear_or_title'
        elif changed(paint,k,code):why[k]='paint_or_seed'
    times=[initial.end]
    for t,k,val in db.execute('select ms,kind,value from health where sid=? and ms between ? and ? order by ms',
                             (initial.sid,initial.end,last)):
        if k in join.BAD or k=='traffic' and not val:raise cue.Stop('期间采集有中断。')
        if k=='traffic':times.append(t)
    times.append(last)
    if max(y-x for x,y in zip(times,times[1:]))>8000:raise cue.Stop('原十件跟踪期间有断流。')
    return dict(reobserved_without_invalidation=10-len(why),causes=dict(Counter(why.values())),
                through_ms=last,substitutions=0,locked_face_mills=sum(r.cost for r in locked))


