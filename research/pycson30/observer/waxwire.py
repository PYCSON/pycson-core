"""Single public first group of /v2/buy-orders. No IO or user names in the output."""
from collections import Counter
import re
import buyer327, waxby
from diagnostic import faults

NAMES=tuple('StatTrak™ '+s+' (Field-Tested)' for s in
     ('Glock-18 | Gold Toof','M4A1-S | Vaporwave','AWP | Wildfire','FAMAS | Commemoration'))
FIELDS={'name','id','game','price','by','amount','filled','filters','allow_trade_locked'}
OWNER=re.compile(r'[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}')
def owner(raw):
    # Documented wire example. Narrow policy, other formats stay unknown.
    if type(raw) is str and OWNER.fullmatch(raw):
        norm=raw.lower()
        if len(set(norm.replace('-','')))>1:return norm

def collect(pages,public,own,probe=None,scope=None):
    raw=[Counter() for _ in NAMES]
    passed=[]
    for r in public:
        if r['name'] not in NAMES:continue
        i=NAMES.index(r['name'])
        c=raw[i]
        c['raw']+=1
        shape=buyer327.shape(r)
        c['by_'+shape]+=1
        uid=owner(r.get('by'))
        form,key=waxby.classify(r,uid)
        if form:c['format_'+form]+=1
        if r['id'] in own:
            c['self']+=1
            continue
        if set(r)-FIELDS or type(r.get('allow_trade_locked')) is not bool:
            c['schema_unknown']+=1
            continue
        if (type(r.get('amount')) is not int or not 1<=r['amount']<=250
            or type(r.get('filled')) is not int or not 0<=r['filled']<r['amount']):
            c['bad_remaining']+=1
            continue
        if type(r.get('price')) is not int or not 0<r['price']<10**9:
            c['bad_price']+=1
            continue
        f=r.get('filters',False)
        if f is not None:
            c['filtered']+=1
            if type(f) is not dict or not f or set(f)-{'float_min','float_max'}:
                c['condition_unknown']+=1
                continue
        if faults(dict(r,by=None)):
            c['bad_order']+=1
            continue
        tag='plain' if f is None else 'wear'
        c[tag]+=1
        c['eligible_by_'+shape]+=1
        span=None if f is None else [f.get('float_min',0),f.get('float_max',1)]
        if scope is not None:
            scope.append((i,r['id'],uid,'uuid' if uid else shape,r['price'],r['amount'],r['filled'],span,r['allow_trade_locked']))
        if form:c['eligible_format_'+form]+=1
        if probe is not None and key is not None:
            probe.append((i,r['id'],key,r['by'],form,r['amount']-r['filled'],span,r['allow_trade_locked'],r['price']))
        if uid is None:
            c['owner_unverified']+=1
            continue
        c['identified_'+tag]+=1
        # Keep a same-order binding. Only the account key establishes a seat.
        passed.append([i,r['id'],uid,r['price'],r['amount']-r['filled'],span,r['allow_trade_locked']])
    return dict(pages=pages,raw=[dict(x) for x in raw],rows=passed)

def short(view):
    return [i for i in range(4) if len({r[2] for r in view['rows'] if r[0]==i})<5]

def possible(info):
    # Necessary condition only. Actual guarded wear comes from the locked ten.
    return all(len({r[2] for r in info['rows'] if r[0]==i})>=5 for i in range(4))

def _sealed(info,alias):
    return dict(pages=info['pages'],raw=info['raw'],
       rows=[[i,alias('order',str(oid)).hex(),alias('buyer',u).hex(),p,q,span,allow]
            for i,oid,u,p,q,span,allow in info['rows']])

def seal(info,alias,codes=None):
    data=_sealed(info,alias)
    if info.get('basis')=='focus_head_pair':
        data['basis']='focus_head_pair'
        data['repeat']=_sealed(info['repeat'],alias) if info['repeat'] else None
        if 'locked_unidentified' in info:
            data['locked_unidentified']=info['locked_unidentified']
        if 'pair_filled' in info:data['pair_filled']=info['pair_filled']
        if 'refresh' in info:
            import waxrefresh
            data['refresh']=waxrefresh.seal(info['refresh'],alias)
        if 'return_hint' in info:
            import waxreturn
            h=info['return_hint']
            data['return_hint']=dict(index=h['index'],rows=waxreturn.seal(h['trace'],h['index'],alias))
        if 'return_check' in info:
            import waxreturn
            probe=info['return_check']
            i=probe['index']
            first,second,single=[waxreturn.seal(r,i,alias) for r in probe['traces']]
            data['return_check']=dict(index=i,pages=probe['pages'],first=first,second=second,single=single)
        if 'scope' in info:
            import waxscope
            data['scope']=waxscope.seal(info['scope'])
            last=info.get('outer_last')
            if last and last.get('gross') and info.get('outer_first_prices'):
                data['outer_pair']=[dict(_sealed(info,alias),gross=info['outer_first_prices']),
                                    dict(_sealed(last,alias),gross=last['gross'])]
        if 'format_pair' in info:
            pair=info['format_pair']
            if len(pair)!=2:raise ValueError('pair')
            for part in pair:waxby.parse(part)
            data['format_pair']=pair
        if 'front100' in info:
            data['front100']=info['front100']
        if 'split' in info:
            z=info['split']
            data['split']=dict(indices=z['indices'],before=_sealed(z['before'],alias),
                after=_sealed(z['after'],alias) if z['after'] else None)
        if 'bridge' in info:
            b=info['bridge']
            data['bridge']=dict(stamp=b['stamp'],asked=[alias('item',k).hex() for k in b['asked']],
              rows=[[codes[r['name']],alias('item',r['id']).hex(),r['mills'],r['wear'],
                     r['paint'],r['seed'],r['delivery']] for r in b['rows']])
    return data
