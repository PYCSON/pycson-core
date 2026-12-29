"""Probe a format bottleneck. No executable books or stable aliases here."""
from collections import Counter
from itertools import pairwise
import re,time
import bands,ten
from verify import check

FORMS=('uuid','uuid_trim','compact','digits','opaque')

def classify(r,uid):
    if uid is not None:return 'uuid',uid
    value=r.get('by')
    if type(value) is not str or not value.strip():return None,None
    if len(value)>128 or not value.isascii():return 'unknown',None
    text=value.strip().lower()
    import waxwire
    trimmed=waxwire.owner(text)
    if trimmed:return 'uuid_trim',trimmed
    if text==str(r.get('id')) or (text.isdigit() and int(text)==r.get('id')):
        return 'order_echo',None
    if re.fullmatch('[0-9a-f]{32}',text):
        norm='-'.join(text[a:b] for a,b in ((0,8),(8,12),(12,16),(16,20),(20,32)))
        if waxwire.owner(norm):return 'compact',norm
        return 'placeholder',None
    if (len(set(text.replace('-','')))<2 or text in
        ('none','null','unknown','anonymous','hidden','private','redacted','undefined','not_available')):
        return 'placeholder',None
    if text!=value.lower() or not re.fullmatch('[a-z0-9_-]{6,128}',text):return 'unknown',None
    if text.isdigit():return 'digits','d/'+str(int(text))
    return 'opaque','t/'+text

def pack(*groups):
    # Ordinals start over for every pair. Raw strings never leave the request worker.
    orders={}; keys={}; exact={}
    def ord_of(table,key):
        return table.setdefault(key,len(table)+1)
    return [[[i,ord_of(orders,k),ord_of(keys,u),ord_of(exact,e),tag,q,span,allow,p]
           for i,k,u,e,tag,q,span,allow,p in rows] for rows in groups]

def parse(rows):
    import waxscan as s
    check(type(rows) is list and len(rows)<=100)
    out={};seen=set()
    for row in rows:
        check(len(row)==8 or (len(row)==9 and type(row[8]) is int and 0<row[8]<10**9))
        i,k,u,e,tag,q,span,allow=row[:8]
        check(type(i)is int and 0<=i<4 and tag in FORMS and type(allow)is bool
              and all(type(x)is int and 1<=x<=200 for x in (k,u,e))
              and k not in seen and type(q)is int and 1<=q<=250)
        seen.add(k)
        interval=s.BASE
        if span is not None:
            try:interval=bands.intersection(['wear',span],s.TRANS[i],s.BASE)
            except ValueError:continue
        if interval:out[k]=(i,u,e,tag,q,span,allow,interval)
    return out

def groups(rows,x):
    return [{k:v for k,v in rows.items() if v[0]==i and v[-1][0]<=x<v[-1][1]} for i in range(4)]

def depths(b):
    return [len({v[1] for v in d.values()}) for d in b]

def possible(rows):
    book=parse(rows)
    ends=sorted({t for v in book.values() for t in v[-1]})
    return [(a,b) for a,b in pairwise(ends) if min(depths(groups(book,a)))>=5]

def trial(pool,first):
    # Decide on a material witness using the first response only. No quote
    # optimization, no access to the second head and no write to Track.locked.
    deadline=time.perf_counter()+.25
    search=ten.Finder(pool)
    for lo,hi in possible(first):
        for g in range(1,10):
            if time.perf_counter()>deadline:raise ten.Incomplete()
            picked=search.minimum(g,lo,hi,deadline,require_new=True)
            if picked:return picked

def compare(first,second,x):
    left,right=(groups(parse(rows),x) for rows in (first,second))
    report=[]
    occurrences={}
    for i,(a,b) in enumerate(zip(left,right)):
        change=Counter()
        kept={}
        for k,v in a.items():
            w=b.get(k)
            if w is None:change['not_reobserved_eligible']+=1
            elif w[1]!=v[1]:change['symbol_changed']+=1
            elif (w[2]!=v[2] or w[3]!=v[3]) and not (v[3]==w[3]=='uuid'):
                change['spelling_changed']+=1
            elif w[5:7]!=v[5:7]:change['terms_changed']+=1
            else:kept[k]=v
        for v in kept.values():
            if v[3]!='uuid':
                # Exact spelling, not just a lossy normalization, must recur.
                occurrences.setdefault((v[1],v[2]),[]).append(i)
        symbols=Counter(v[1] for v in kept.values())
        typed=Counter(v[3] for v in kept.values())
        report.append(dict(strict_first=len({v[1] for v in a.values() if v[3]=='uuid'}),
                strict_repeated=len({v[1] for v in kept.values() if v[3]=='uuid'}),
                first_symbols=depths([a])[0],second_symbols=depths([b])[0],
                repeated_symbols=len(symbols),repeated_orders_by_format=dict(typed),
                cross_order_symbols=sum(n>1 for n in symbols.values()),
                min_remaining=min((min(v[4],b[k][4]) for k,v in kept.items()),default=None),
                changes=dict(change)))
    return report,dict(unverified_exact_strings=len(occurrences),
       on_multiple_orders=sum(len(items)>1 for items in occurrences.values()),
       on_multiple_products=sum(len(set(items))>1 for items in occurrences.values()))

def audit(db,pin,clock,end,extra,locked,seq):
    import waxscan as s
    first,second=extra['format_pair']
    rep=dict(seq=seq,confirmed_additional_buyers=0,identity_confirmed=False,
             status='unchecked',first_raw=extra['raw'],second_raw=extra['repeat']['raw'])
    try:
        check('split' not in extra and len(first)<=extra['pages'][0][2]
              and len(second)<=extra['repeat']['pages'][0][2])
        pair=s.confirm_clock(clock,extra['repeat'],end)
        s.health(db,pin.sid,pin.end,pair['last'])
        pool=None if locked is not None else ten.material(db,pin,clock['cut'])[0]
        picked=locked if locked is not None else trial(pool,first)
        if not picked:
            rep['status']='no_material_witness'
            return rep
        rep['retained']=sum(r.stable for r in picked)
        rep['source']='locked' if locked else 'diagnostic_only'
        x=sum(r.wear for r in picked)/10
        rep['at_mean']=str(x)
        rep['products'],rep['reuse']=compare(first,second,x)
        if locked is None:
            seen=ten.survived(db,pin,clock['cut'],pair['last'],picked)
            rep['tape_ok']=seen['not_invalidated']
        else:
            # A failed strict C/D cannot be rescued with unverified tokens.
            rep['status']='locked_diagnostic_only'
            return rep
        rep['mid']=s.midpoint(db,pin,pair,extra['bridge'],picked,{})
        rep['span_ms']=pair['repeat_span_ms']
        if rep['tape_ok']!=10 or rep['mid']['original_ok']!=10:rep['status']='material_not_verified'
        elif min(x['repeated_symbols'] for x in rep['products'])<5:rep['status']='symbol_short'
        else:rep['status']='format_review_only'
        # Fixed witness chosen and verified before any bound. A retrospective
        # failure cannot substitute a different ten. Never run on a locked C/D.
        if rep['status'] in ('format_review_only','symbol_short'):
            import waxreach
            rep['reach']=waxreach.audit(pool,first,second,x)
    except (s.Skip,s.cue.Stop,ten.Incomplete,KeyError,IndexError,TypeError,ValueError,ArithmeticError) as e:
        rep['status']=str(e) if isinstance(e,s.Skip) else 'audit_unknown'
    return rep
