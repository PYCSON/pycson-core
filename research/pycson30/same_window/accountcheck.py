"""Read-only comparison after the B1 choice. Never supplies bids to the solver.

Rows come from validated, page-bound action attributes. The buyer attribute
and the nested profile have the SAME source. A one-to-one assignment is a
necessary consistency check only. A shop can merge seats, never create them.
"""
from collections import Counter, defaultdict
import expiryproof, counterflow, orderchange, bands, exposure, identity, ten, windowproof

PROFILE = 1 << windowproof.FIELDS.index('profile')
EXPIRY = 1 << windowproof.FIELDS.index('expiry')

def offer_key(r,m):
    return r['user'],m['profile'],m.get('shop'),r['link']

def role(r,m):
    if r['link']=='linked':return 'equal'
    return 'canonical' if r['user']==m['profile'] else 'different'

def collisions(rounds,links,bad):
    # If a person identifier is reused in another role in a chain or a cycle,
    # exclude the entire component, even if the last edge looks one-to-one.
    outer=defaultdict(set)
    inner=defaultdict(set)
    contaminated=set()
    for rnd in rounds:
        for p in rnd['pages']:
            for r,m in zip(p['diagnostic']['rows'],p['paired'],strict=True):
                u,v=r['user'],m.get('profile')
                if not u or not v:continue
                a=links.account[u]
                outer[a].add(u)
                inner[a].add((v,r['link']))
                if u in bad or u in links.split or m.get('cancel_action'):
                    contaminated.add(links.group[u])
    return {u for u,a in links.account.items()
            if len(outer[a])!=1 or len(inner[a])!=1 or links.group[u] in contaminated}

def measure(rounds,locked,paired):
    """Build only the latest view. Caller has checked B/C/D material survival
    and the 30 s clocks. Each prefix has its own immutable saved result.
    """
    assert 2<=len(rounds)<=4
    x=sum(t.wear for t in locked)/10
    g=sum(t.family==0 for t in locked)
    cost=sum(t.cost for t in locked)
    plan=sum(t.base for t in locked)
    links=identity.Links(rounds)
    bad=paired.conflicts(*rounds)
    blocked=collisions(rounds,links,bad)
    maps=bands.mapping(exposure.PR)
    domain=bands.bounds(exposure.PR)
    timed=all(r['audit']['order_clock']['status']=='bounded' and r.get('supply_mode')
              and r['audit'].get('supply_pages')==[True]*len(exposure.G) and not r['audit'].get('source_changed')
              for r in rounds)
    check_plan=len(locked)==10 and plan in (8,9)
    probe=expiryproof.controls(rounds)
    bound=[];offers=[]
    pages=[]; books=[]; ordinary=[]; unchanged=[]; moves=[]
    for group in zip(*(r['pages'] for r in rounds),strict=True):
        goods=group[0]['goods']
        assert all(p['goods']==goods for p in group)
        # Ignore page order and local clock drift. Identical content is not
        # evidence of another independent book, even with a new HTTP date.
        def signature(page):
            return Counter((r['oid'],offer_key(r,m),m['tag'],r['fen'],m['shown'],
                            r['num'][1],r['real'][1],r['frozen'][1],r['active'])
                           for r,m in paired.by_order(page))
        unchanged.append(signature(group[-2])==signature(group[-1]))
        rejected=Counter()
        def base(r,m):
            if not m.get('supply_match') or m.get('supply_block'):return 'no_button'
            if not m.get('shop'):return 'missing_shop'
            if r['user'] in blocked:return 'mapping_conflict'
            if not paired.eligible(r,m,bad):return 'ineligible'
            z=bands.intersection(r['cond'],maps[goods],domain)
            if not z or not z[0]<=x<z[1]:return 'wear_or_terms'
            return None
        # B1 AND B2 must contain the same whole order, price and conditions.
        # Exclude the profile bit only for a separately labelled sensitivity.
        right={r['oid']:(r,m) for r,m in paired.by_order(group[1]) if r['oid']}
        anchor=[]; original_mask={}
        for r,m in paired.by_order(group[0]):
            item=right.get(r['oid'])
            why=base(r,m) or (base(*item) if item else 'order_gone')
            if not why:why=paired.reason(r,m,item,bad)
            if not why and offer_key(r,m)!=offer_key(*item):why='changed_pair'
            if why:
                rejected[why]+=1
                continue
            anchor.append(item)
            original_mask[r["oid"]]=windowproof.missing(r,m)
        def gid(t):return links.group[t[0]['user']]
        def unique(rows):return len({gid(t) for t in rows})
        def missing(t):return windowproof.missing(*t)&~PROFILE
        def either(t):return missing(t)|(original_mask[t[0]["oid"]]&~PROFILE)
        ready=[t for t in anchor if not either(t)]
        # Non-identity blockers are measured even when all profiles differ.
        only_expiry=[t for t in anchor if either(t)==EXPIRY and t[0]['expiry'][0]=='null']
        if timed and check_plan:
            offers.append([])
            bound.append(expiryproof.page_bound(rounds,len(pages),ready,only_expiry,base,
                                                   gid,offer_key,paired,probe,offers[-1]))
        now=ready
        for page in group[2:]:
            prev={offer_key(*t) for t in now}
            now=[(r,m) for r,m in paired.by_order(page)
                 if offer_key(r,m) in prev and not base(r,m) and not missing((r,m))]
        # Always re-sort using this read's price, never B's price in C or D.
        def reduce(rows):
            best={}
            for t in rows:
                k=gid(t)
                if k not in best or t[0]['fen']>best[k][0]['fen']:best[k]=t
            return sorted(best.values(),key=lambda t:-t[0]['fen'])
        direct=reduce(t for t in now if role(*t)=='equal')
        book=reduce(now)
        books.append(book);ordinary.append(direct)
        if len(rounds)==2:
            counterflow.pin(rounds[1],len(moves),direct,book,only_expiry,gid)
        counterflow.observe(rounds,len(moves),bad|blocked,gid,paired)
        moves.append(orderchange.compare(rounds,len(moves),(direct,book),base,missing,role,paired))
        pages.append(dict(goods=goods,b_order_pairs=len(anchor),b_rejections=dict(rejected),
            b_bound_groups=unique(anchor),b_complete_except_identity=unique(ready),
            b_extra_if_null_expiry_allowed_count_only=unique(ready+only_expiry)-unique(ready),
            active_account_pairs=len({offer_key(*t) for t in now}),group_depth=len(book),
            equal_only_depth=len(direct),extra_after_merge=len(book)-len(direct),
            short_of_five=max(0,5-len(book)),
            filled_by_mapping_to_five=min(5,len(book))-min(5,len(direct)),
            selected_role_counts=dict(Counter(role(*t) for t in book))))
    rounds[-1]['_exit_offers']=offers
    rounds[-1]['_expiry_bound']=expiryproof.summarize(rounds,timed and check_plan,bound,probe)
    def price(b):
        q=ten.rate(b,g,cost) if timed and check_plan else None
        return q[0] if q else None
    return dict(through=('B2','C','D')[len(rounds)-2],pages=pages,all_pages_bound=timed,
            order_changes=orderchange.summary(moves),
            unchanged_order_content_from_previous=unchanged,
            original_8_or_9=check_plan,base_count=plan,retained_count=sum(t.stable for t in locked),locked_face_mills=cost,
            groups_by_product=list(map(len,books)),
            equal_only_by_product=list(map(len,ordinary)),
            conditional_234_fen=[[r['fen'] for r,m in b[2:5]] if len(b)>=5 else None for b in books] if timed and check_plan else None,
            equal_only_pressure=price(ordinary),mapped_pressure=price(books))

def append(chain,rounds,locked,paired):
    if not rounds[0].get('supply_mode'):return
    check=chain.setdefault('account_trace',dict(cuts=[],used_for_selection=False,
          buyer_confirmed=False,executable=False,real_ev_usd=None,
          anchored_on_B2=True,fresh_server_book_proven=False,independent_samples_added=0,conditional_stress_each_read=None))
    cuts=check['cuts']
    assert len(cuts)==len(rounds)-2
    cuts.append(measure(rounds,locked,paired))
    evidence=chain.setdefault('expiry_evidence',dict(cuts=[],same_furnace_C_D=None,
                used_in_selection=False,used_in_pricing=False,verified_buyers=0,
                added_market_windows=0,execution_verified=False))
    evidence['cuts'].append(rounds[-1]['_expiry_bound'])
    if len(cuts)==3 and all(v['measured'] for v in evidence['cuts']):
        evidence['same_furnace_C_D']=evidence['cuts'][-1]['direct']
    if len(cuts)==3:
        values=[c['mapped_pressure'] for c in cuts]
        if all(values):check['conditional_stress_each_read']=all(v['pressure_line_stress'] for v in values)
