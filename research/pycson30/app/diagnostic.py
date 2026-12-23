"""Local accounting of the two public passes. Never serialize raw rows or IDs."""
from collections import Counter,defaultdict

def shape(row,k):
    if k not in row:return 'missing'
    v=row[k]
    if v is None:return 'null'
    if isinstance(v,str):
        if not v.strip():return 'blank'
        if k!='by' and v.isascii() and v.isdecimal():return 'digits'
    return type(v).__name__

def faults(r):
    out=[]
    if shape(r,'by') not in ('str','null'):out.append('buyer_'+shape(r,'by'))
    for k in ('price','amount','filled'):
        if type(r.get(k)) is not int:out.append(k+'_'+shape(r,k))
    if type(r.get('price')) is int and not 0<r['price']<=10**9:out.append('price_range')
    if type(r.get('amount')) is type(r.get('filled')) is int and not 0<=r['filled']<r['amount']:
        out.append('quantity')
    if 'filters' not in r:return out+['filters_missing']
    f=r['filters']
    if f is None:return out
    if type(f) is not dict:return out+['filters_'+shape(r,'filters')]
    if not f:return out+['filters_empty']
    special={'phase','paint_seeds','stickers','charm_id','charm_pattern_min','charm_pattern_max'}
    out.extend('filter_'+k for k in sorted(special.intersection(f)))
    if set(f)-special-{'float_min','float_max'}:out.append('filter_other')
    lo,hi=f.get('float_min',0),f.get('float_max',1)
    if not (all(type(v) in (int,float) and 0<=v<=1 for v in (lo,hi)) and lo<hi):
        out.append('float_range')
    return out

def audit(a,b,own,kept,unknown=()):
    def groups(rows):
        g=defaultdict(list)
        for r in rows:g[r['id']].append(r)
        return g
    left,right=groups(a),groups(b)
    def stage(rows,rows_by_id,other):
        count=Counter()
        details=[]
        for r in rows:
            i=r['id']; peers=other.get(i,[])
            t=peers[0] if len(peers)==1 else None
            bad=faults(r)
            if i in own:why='own'
            elif len(rows_by_id[i])!=1:why='duplicate'
            elif not peers:why='not_seen_again'
            elif not t:why='other_duplicate'
            elif bad:why=bad[0]
            elif faults(t):why='other_invalid'
            elif r['by']!=t['by']:why='buyer_changed'
            elif r['filters']!=t['filters']:why='filters_changed'
            elif r['by'] is None:why='unknown_id_quote'
            else:why='kept'
            count[why]+=1
            d=dict(reason=why)
            if why!='own':
                if type(r.get('price')) is int and 0<r['price']<=10**9:d['mills']=r['price']
                if bad:d['flags']=bad
                f=r.get('filters')
                if isinstance(f,dict):
                    for k in ('float_min','float_max'):
                        if type(f.get(k)) in (int,float) and 0<=f[k]<=1:d[k]=f[k]
                if t is not None:
                    d['same_buyer']=(r['by']==t['by']) if shape(r,'by')==shape(t,'by')=='str' else None
                    d['same_conditions']=r.get('filters')==t.get('filters')
            details.append(d)
        if count['kept']!=len(kept) or count['unknown_id_quote']!=len(unknown) or sum(count.values())!=len(rows):raise ValueError('accounting')
        return dict(reasons=dict(count),rows=details)
    first=stage(a,left,right)
    second=stage(b,right,left)
    return dict(common_ids=len(left.keys() & right.keys()),first=first,second=second)
