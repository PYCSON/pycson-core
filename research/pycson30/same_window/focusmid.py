"""Positive readback of the original B listings between two Waxpeer books."""
from collections import Counter
import struct
from verify import check


def reason(old,row):
    if row.get('name')!=old['name'] or row.get('game','csgo')!='csgo':
        return 'title'
    if (row.get('delivery')!=old['delivery'] or row.get('delivery') not in ('instant','regular')
        or row.get('unlock_at') or row.get('send_until')):
        return 'delivery'
    w=row.get('float')
    if type(w) not in (float,int) or not 0<=w<=1 or struct.pack('!f',w)!=struct.pack('!f',old['wear']):
        return 'wear'
    for field,prior in [('paint_index',old['paint']),('paint_seed',old['seed'])]:
        value=row.get(field)
        if ((value is not None and (type(value) is not int or not 0<=value<2**31))
            or (prior is not None and prior!=value)):
            return 'paint'
    price=row.get('price')
    if type(price) is not int or price<=0 or price>old['mills']:return 'price'
    return 'same' if price==old['mills'] else 'lower'


def capture(material,raw,alias,anchor,begin,end):
    # The collector already writes B in this order. Bind by its local item
    # pseudonyms too, so a reordered reply or a different scan cannot substitute.
    ids=[r['id'] for r in material]
    check(8<=len(ids)<=150 and len(set(ids))==len(ids))
    grouped={i:[] for i in ids}
    for row in raw:
        key=row.get('item_id')
        if type(key) in (int,str) and str(key) in grouped:grouped[str(key)].append(row)
    states={}
    for old in material:
        rows=grouped[old['id']]
        why='absent' if not rows else 'duplicate' if len(rows)>1 else reason(old,rows[0])
        states[alias('item',old['id']).hex()]=why
    return dict(anchor=anchor,begin=begin,end=end,states=states)


def verify(mid,bounds,anchor,keys,base,pair):
    # An earlier HTTP result could have been cached for 1 s. The later
    # book must still be newer than the entire material request.
    _,before,after,_=bounds
    if not (mid['anchor']==anchor and before<mid['begin']<=mid['end']<after-1000):
        return dict(status='clock_or_cache')
    proof=review_states(mid,keys,base,pair)
    if 'end' in proof:
        proof.update(second_cache_margin_ms=after-mid['end']-1000,continuous_presence_proven=False)
    return proof


def review_states(mid,keys,base,pair):
    states=mid['states']
    if set(states)!=set(keys):return dict(status='anchor_mismatch')
    check(all(t in ('same','lower','absent','duplicate','title','delivery','wear','paint','price')
              for t in states.values()))
    def review(lots):
        reasons=Counter(states[t.key] for t in lots)
        held=reasons.pop('same',0)
        lower=reasons.pop('lower',0)
        return dict(held=held+lower,lower_at_original_cost=lower,failed=dict(reasons))
    check(len(base)==8 and len(pair) in (0,2))
    first=review(base)
    extra=review(pair)
    status=('base_short' if first['held']!=8 else
            'supplement_short' if extra['held']!=len(pair) else 'visible')
    return dict(status=status,base=first,supplements=extra,begin=mid['begin'],end=mid['end'])


def gate(result,mid,anchor,keys,chosen,pair):
    if 'bounds' not in result:return result
    proof=verify(mid,result['bounds'],anchor,keys,chosen,pair)
    result['midpoint']=proof
    if proof['status']!='visible':
        result.pop('pressure_only',None)
        result['book_status']=result['status']
        result['status']='mid_'+proof['status']
    return result
