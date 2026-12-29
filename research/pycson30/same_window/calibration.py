"""B2-only sensitivity to a change of clock offset between the two sweeps.
No request, selection, actual drift estimate or positive expiry inference.
"""
from collections import Counter
from math import inf

import accountcheck
import bands
import exposure
import firstbirth
import identity
import later
import paired
import ten
import windowproof


def allowance(span, cut, stamps, bounds):
    """Largest integer drift budget certifying a fixed creation interval.
    The constant-offset intervals must intersect. -1 means no certificate,
    infinity means independent sweeps suffice. Each sweep is internally rigid.
    """
    (a,b),(c,d)=bounds
    if max(a,c)>min(b,d):
        raise ValueError("incompatible sweeps")
    l,h=span
    if h<l:
        raise ValueError("invalid interval")
    # For |x-y|<=e the largest B1 offset is min(b,d+e). Material
    # completion precedes B1 and its clock is modelled with B1's offset.
    cap=inf if cut+b<l else l-cut-d-1
    # The smallest B1 offset is max(a,c-e). B2 is symmetric.
    for (start,_,date),own,other in zip(stamps,(a,c),(c,a),strict=True):
        if max(date,start+own)<h:
            cap=min(cap,start+other-h)
    return max(-1,cap)


def compatible(left,right,group,blocked,x):
    domain=bands.bounds(exposure.PR)
    transforms=bands.mapping(exposure.PR)
    pages=[]; diagnostics=[]
    for j,p in enumerate(left['pages']):
        prior=later.rows(left,j)
        after=later.rows(right,j)
        page=[]; counts=Counter()
        for oid,item in prior.items():
            nxt=after.get(oid)
            if not item or not nxt:
                counts['absent_or_ambiguous']+=1
                continue
            r,m=item
            s,n=nxt
            if (paired.reason(r,m,nxt,blocked) or r['order_type']!=s['order_type']
                or not paired.eligible(r,m,blocked) or accountcheck.offer_key(r,m)!=accountcheck.offer_key(s,n)
                or not m.get('shop') or r['link']!='linked' or not all(
                    u.get('supply_match') for u in (m,n))):
                counts['changed_or_unlinked']+=1
                continue
            mask=windowproof.missing(r,m)|windowproof.missing(s,n)
            if mask and not (mask==2 and r['expiry']==s['expiry']==['null','unknown','unknown']):
                counts['terms_or_quantity']+=1
                continue
            wear=bands.intersection(r['cond'],transforms[p['goods']],domain)
            if not wear or not wear[0]<=x<wear[1]:
                counts['wear']+=1
                continue
            u,v=(read['_birth'][j].get(oid) for read in (left,right))
            if (not u or not v or not u[0] or u[0]!=v[0] or u[2:]!=v[2:] or u[2:]!=(r["order_type"],m["tag"]) or
                any(z[1] in ('before_creation','after_date') for z in (u,v))):
                counts['unusable_creation']+=1
                continue
            counts['explicit' if not mask else 'null_expiry']+=1
            page.append((group[r['user']],u[0],r['fen'],not mask))
        pages.append(page);diagnostics.append(dict(counts))
    return pages,diagnostics


def budget(pages):
    """Each group needs one intact row. A five-group bottleneck per page."""
    limits=[]
    for rows in pages:
        groups={}
        for group,cap,_,_ in rows:
            groups[group]=max(groups.get(group,-1),cap)
        if len(groups)<5:
            return -1
        limits.append(sorted(groups.values(),reverse=True)[4])
    return min(limits)


def score(pages,drift,g,cost):
    books=[];explicit=[]
    for rows in pages:
        best={};known=set()
        for group,cap,fen,dated in rows:
            if cap<drift:continue
            best[group]=max(best.get(group,0),fen)
            if dated:known.add(group)
        books.append([({'fen':price,'user':i},None)
                      for i,price in enumerate(sorted(best.values(),reverse=True))])
        explicit.append(len(known))
    rated=ten.rate(books,g,cost)
    return dict(depth=list(map(len,books)),seats=sum(min(5,len(x)) for x in books),
                explicit_depth=explicit,conditional_only=rated[0] if rated else None)


def measure(session):
    out=dict(scope='B2',added_samples=0,verified_buyers=0,execution_verified=False,
             material_reselected=False,used_for_selection=False,expiry_inferred=False,
             observed_drift_ms=None,real_ev_usd=None)
    gate=session.gate['before_pages']
    if (gate.get('at_first',{}).get('not_invalidated')!=10 or
        gate.get('through_second')!=10 or
        not getattr(session,'chain',{}).get('B_clock',{}).get('conservative_30s')):
        return dict(out,status='not_bracketed')
    left,right=session.left,session.right
    locked=session.locked
    if (not locked or len(locked)!=10 or right['stop']>session.deadline or
        left['stamps'][0][0]<session.release or
        any(not r.get('supply_mode') or r['audit']['order_clock']['status']!='bounded'
            or r['audit'].get('supply_pages')!=[True]*4 or r['audit'].get('source_changed')
            for r in (left,right))):
        return dict(out,status='unsupported')
    if not paired.timecheck(left,right)['compatible']:
        return dict(out,status='incompatible')
    bounds=[paired.offset(r['stamps']) for r in (left,right)]
    (a,b),(c,d)=bounds
    cut=max(left['material_end'],*(max(t.since,t.quote_since) for t in locked))
    links=identity.Links([left,right])
    blocked=accountcheck.collisions([left,right],links,paired.conflicts(left,right))
    rows,counts=compatible(left,right,links.group,blocked,sum(t.wear for t in locked)/10)
    pages=[]
    for j,page in enumerate(rows):
        stamps=[r['stamps'][j] for r in (left,right)]
        pages.append([(k,allowance(span,cut,stamps,bounds),price,explicit)
                      for k,span,price,explicit in page])
    limit=budget(pages)
    g=sum(t.family==0 for t in locked)
    cost=sum(t.cost for t in locked)
    standalone=score(pages,inf,g,cost)
    fixed=score(pages,0,g,cost)
    out.update(status='bounded',b1_width_ms=b-a,joint_width_ms=min(b,d)-max(a,c),
               page_filters=counts,independent_offsets=standalone,constant_offset=fixed,
               recovered_seats=fixed['seats']-standalone['seats'],
               depth_basis='independent_offsets' if limit==inf else
               'insufficient' if limit<0 else 'depends_on_drift')
    if 0<=limit<inf:
        out.update(last_full_depth_ms=limit,at_limit=score(pages,limit,g,cost),
                   one_ms_beyond=score(pages,limit+1,g,cost))
    return out


class Observed(firstbirth.Observed):
    def second_report(self):
        if hasattr(self,'pool') and hasattr(self,'right'):
            return measure(self)


def present(report):
    text=firstbirth.present(report)
    z=report.get('second_birth',{})
    if z.get('status')!='bounded':return text
    a=z['independent_offsets']['seats'];b=z['constant_offset']['seats']
    note=f' 两遍同单核对，分开估时有 {a}/20 席，固定时差假设下有 {b}/20 席。'
    if 'last_full_depth_ms' in z:
        note+=f" 满席要求两遍时差变化不超过 {z['last_full_depth_ms']} 毫秒，实际偏差未知。"
    return text+note
