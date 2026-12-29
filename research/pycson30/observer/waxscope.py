"""Query-width contrast only. Never update the four-name book or a lock."""
from collections import Counter
from itertools import pairwise
import time
import bands,ten
from verify import check

DEFECT=('missing','null','blank','integer','other')
KINDS=(*DEFECT,'uuid','string')

def pack(index,rows):
    # Only local ordinals and an enumerated shape survive. No identifier exported.
    ids={};users={}
    return [[[ids.setdefault(k,len(ids)+1),users.setdefault(uid,len(users)+1) if uid else 0,
              tag,p,n,f,span,allow] for i,k,uid,tag,p,n,f,span,allow in page if i==index]
            for page in rows]

def parse(index,rows):
    import waxscan as s
    check(type(index)is int and 0<=index<4 and type(rows)is list and len(rows)<=100)
    out={}
    for k,u,tag,p,n,f,span,allow in rows:
        check(type(k)is int and 1<=k<=400 and k not in out and type(u)is int and 0<=u<=400
              and tag in KINDS and (tag=='uuid')==(u>0) and type(p)is int and 0<p<10**9
              and type(n)is type(f)is int and 0<=f<n<=250 and type(allow)is bool)
        try:
            interval=s.BASE if span is None else bands.intersection(['wear',span],s.TRANS[index],s.BASE)
        except ValueError:continue
        if interval:out[k]=(u,tag,p,n,f,span,allow,interval)
    return out

def eligible(first):
    # Unknowns count only towards an ORDER-count gate, never towards depth.
    ends=sorted({z for v in first.values() for z in v[-1]})
    for a,b in pairwise(ends):
        active=[v for v in first.values() if v[-1][0]<=a<v[-1][1]]
        users={v[0] for v in active if v[0]}
        hidden=sum(v[1] in DEFECT for v in active)
        if len(users)<5<=len(users)+hidden:yield a,b

def target(rows,short):
    # Closest short product first. The choice sees no singleton response.
    for i in sorted(short,key=lambda i:(-len({r[2] for r in rows if r[0]==i and r[2]}),i)):
        if any(eligible(parse(i,pack(i,[rows])[0]))):return i

def seal(probe):
    i=probe['index']
    check(len(probe['reads'])==4 and len(probe['pages'])==3)
    for rows in probe['reads']:parse(i,rows)
    result={k:probe[k] for k in ('index','reads','pages','raw','passive')}
    if probe.get('cut_probe') is True:
        check(probe['passive'] is False)
        result['cut_probe']=True
    return result

def trial(pool,first):
    deadline=time.perf_counter()+.25
    finder=ten.Finder(pool)
    for a,b in eligible(first):
        for g in range(1,10):
            if time.perf_counter()>deadline:raise ten.Incomplete()
            pick=finder.minimum(g,a,b,deadline,require_new=True)
            if pick:return pick

def contrast(books,x):
    groups=[{k:v for k,v in b.items() if v[-1][0]<=x<v[-1][1]} for b in books]
    base,one,two,last=groups
    counts=Counter()
    transitions=Counter()
    outer=set();inner=set();recovered=set();remaining=[]
    for k,a in base.items():
        if any(k not in b for b in groups[1:]):
            counts['missing_or_ineligible']+=1
            continue
        b,c,d=one[k],two[k],last[k]
        if len({v[0] for v in (a,b,c,d) if v[0]})>1:
            counts['binding_conflict']+=1
            continue
        if any(t[2:]!=a[2:] for t in (b,c,d)):
            counts['quote_quantity_or_terms_changed']+=1
            continue
        if a[:2]!=d[:2] or b[:2]!=c[:2]:
            counts['unstable_shape']+=1
            continue
        transitions[a[1]+'->'+b[1]]+=1
        counts['same_order']+=1
        remaining.append(a[3]-a[4])
        if a[0]:outer.add(a[0])
        if b[0]:inner.add(b[0])
        if a[1] in DEFECT and b[0]:recovered.add(b[0])
    # No union of seller/buyer tables. Check the singleton by itself.
    if counts['binding_conflict']:status='conflict_unknown'
    elif not counts['same_order']:status='no_comparable_orders'
    elif len(outer)<5<=len(inner) and len(inner-(recovered-outer))<5:
        status='singleton_fifth_observed'
    elif recovered-outer:status='singleton_gain_only'
    elif any(k.split('->')[0] in DEFECT for k in transitions):status='no_distinct_gain'
    else:status='no_comparable_defect'
    return dict(status=status,compared=dict(counts),transitions=dict(transitions),
        matched_group_uuid=len(outer),matched_single_uuid=len(inner),
        recovered_uuid_not_in_matched_group=len(recovered-outer),
        min_remaining=min(remaining,default=None),
        eligible_orders_at_mean=list(map(len,groups)),
        uuid_per_read=[len({v[0] for v in b.values() if v[0]}) for b in groups])

def audit(db,pin,clock,end,extra,locked,seq):
    import waxscan as s
    probe=extra['scope']
    i=probe['index']
    rep=dict(seq=seq,index=i,passive=probe['passive'],added_buyers=0,diagnostic_only=True,
             raw=probe['raw'],status='invalid_unknown')
    try:
        books=[parse(i,rows) for rows in probe['reads']]
        before,after,last=probe['pages']
        check(all(len(p)==1 and p[0][0] is False and type(p[0][2]) is int and
                  len(rows)<=p[0][2]<=100 for p,rows in zip(probe['pages'],probe['reads'][1:])))
        if any(p[0][1] is None for p in probe['pages']):raise s.Skip('scope_clock_missing')
        outer=s.confirm_clock(dict(clock),dict(pages=last),end)
        a,b,d=before[0][1];u,v,e=after[0][1]
        check(all(type(z)is int and z>0 for z in (a,b,d,u,v,e)) and d%1000==e%1000==0)
        if not (clock['last']<a-1000 and a<=b<u-1000 and u<=v<outer['repeat_start']-1000
                and clock['first_date']<d<e<outer['repeat_date']):raise s.Skip('scope_overlap')
        lo,hi=outer['offset_range_ms']
        lo,hi=max(lo,d-b,e-v),min(hi,d+1999-a,e+1999-u)
        if lo>hi:raise s.Skip('scope_date_mismatch')
        outer.update(offset_range_ms=[lo,hi],first_date=d,repeat_date=e,exclusion_end=b,repeat_start=u)
        s.health(db,pin.sid,pin.end,outer['last'])
        pool=None if locked is not None else ten.material(db,pin,clock['cut'])[0]
        cut=probe.get('cut_probe') is True and locked is None
        if cut:
            import waxcut
            rep['cut_probe']=True
            frames,_=s.cue.material_hash(db,pin.seq)
            rep['joint_span_ms']=outer['last']-frames[-1][2]
            if not 0<rep['joint_span_ms']<=30000:raise s.Skip('cut_over_30s')
            picked,roles,search_pick,meta=waxcut.witness(db,pin,pool,extra,books[0],i)
            rep['cut']=meta
        else:
            picked=locked if locked is not None else trial(pool,books[0])
        if not picked:raise s.Skip('no_material_witness')
        x=sum(r.wear for r in picked)/10
        rep.update(retained=sum(r.stable for r in picked),mean=str(x),
                   face_mills=sum(r.cost for r in picked),source='existing_lock' if locked else 'diagnostic',
                   span_ms=outer['repeat_span_ms'],ask_end_ms=pin.end,
                   public_windows_ms=[[clock['first_ms'],extra['pages'][0][1][1]],[a,b],[u,v],last[0][1][:2]])
        rep['mid']=s.midpoint(db,pin,outer,extra['bridge'],picked,{})
        rep['mid_window_ms']=[outer['mid_start'],outer['mid_end']]
        if locked is not None:
            # Formal C/D independently owns its original timeline and result.
            raise s.Skip('formal_lock_in_progress')
        seen=ten.survived(db,pin,clock['cut'],outer['last'],picked)
        rep['tape_ok']=seen['not_invalidated']
        if rep['tape_ok']!=10 or rep['mid']['original_ok']!=10:raise s.Skip('material_not_verified')
        rep.update(contrast(books,x))
        pair=extra.get('outer_pair')
        if pair and rep['status']!='conflict_unknown':
            import waxjoint
            if len(pair)==2 and pair[0]['pages']==extra['pages'] and pair[1]['pages']==last:
                if cut:
                    check(pair[0]['rows']==extra['rows'] and not probe['passive'])
                    rep['outer_veto']=waxjoint.audit(pair,roles,search_pick)
                    rep['cut']['contrast']=waxcut.paired(pair,books,i,x,meta,rep['face_mills'])
                else:
                    rep['outer_veto']=waxjoint.audit(pair,pool,picked)
    except s.Skip as ex:rep['status']=str(ex)
    except (s.cue.Stop,ten.Incomplete,KeyError,IndexError,TypeError,ValueError,ArithmeticError,AssertionError):
        rep['status']='invalid_unknown'
    return rep
