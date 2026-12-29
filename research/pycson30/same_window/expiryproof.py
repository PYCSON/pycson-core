"""Expiry evidence on the original ten, count only. No inferred TTL or price.
All aliases and per-order paths live only during one B/C/D observation.
"""
from collections import Counter, defaultdict
from verify import alias, check
import windowproof

NULL=['null','unknown','unknown']
EXPIRY=1<<windowproof.FIELDS.index('expiry')
PROFILE=1<<windowproof.FIELDS.index('profile')


def extract(pages,audit):
    """Strip optional panel diagnostics before ordinary comparisons."""
    flags={'ep' in m for p in pages for m in p['paired']}
    check(len(flags)<=1)
    if flags!={True}:return None
    data=[];summary=[]
    for p in pages:
        counts=Counter()
        rows={}
        for row,m in zip(p['diagnostic']['rows'],p['paired'],strict=True):
            x=m.pop('ep')
            check(type(x) is list and len(x)==5)
            keys,src,ttl,proxy,hint=x
            check(all(type(k) is int and 0<=k<=7 for k in x[:3]))
            check((not src or keys&1) and (not ttl or keys&2))
            check(proxy is None or (type(proxy)is str and alias(proxy)))
            check((hint is None and not(src or ttl)) or
                  ((src or ttl) and type(hint)is str and alias(hint)))
            oid=row['oid']
            if oid:rows[oid]=tuple(x) if oid not in rows else None
            counts['rows']+=1
            if row['expiry']==NULL:
                counts['explicit_null']+=1
                for k,v in [('source_like_key',keys&1),('duration_like_key',keys&2),
                            ('other_extra_keys',keys&4),('api_literal',src==1),
                            ('no_fixed_literal',ttl==1),('unclassified_or_negative',
                               (src not in (0,1) or ttl not in (0,1)))]:
                    if v:counts[k]+=1
            elif row['expiry'][0]=='missing':counts['missing']+=1
            elif row['expiry'][1] in ('ms','s'):counts['explicit_time']+=1
            else:counts['invalid']+=1
        data.append(rows);summary.append(dict(sorted(counts.items())))
    audit['expiry_probe']=summary
    return data


def controls(rounds):
    """Falsification only. Matching a finite order contradicts a universal
    inference rule. Absence of a counterexample never validates the rule.
    """
    if any(r.get('expiry_sources') is None for r in rounds):return None
    profiles=set();conflicts=set()
    for rnd in rounds:
        for p,records in zip(rnd['pages'],rnd['expiry_sources'],strict=True):
            for r in p['diagnostic']['rows']:
                facts=records.get(r['oid'])
                if r['expiry'][1] not in ('ms','s') or not facts:continue
                _,src,ttl,proxy,_=facts
                if proxy:profiles.add(proxy)
                if src==1:conflicts.add('api')
                if ttl==1:conflicts.add('duration')
    return profiles,conflicts


def cover(explicit,masks,full):
    """Minimum distinct unresolved order+terms needed for one account.
    B1+B2 is one bit. C and D each consume their own bit. Up to eight states.
    """
    dp={explicit:0}
    for mask in set(masks):
        for state,cost in list(dp.items()):
            nxt=state|mask
            dp[nxt]=min(dp.get(nxt,cost+1),cost+1)
    return dp.get(full)


def page_bound(rounds,index,ready,unresolved,base,gid,offer_key,paired,controls_seen,offers=None):
    """Upper bound on groups even if EVERY explicit null could be resolved.
    Match the account in every observed round. Shop links only merge groups.
    A new order in C/D requires separate proof; it cannot repair an earlier miss.
    """
    n=len(rounds)
    full=(1<<(n-1))-1
    pages=[p['pages'][index] for p in rounds]
    sessions=[{} if r.get('expiry_sources') is None else r['expiry_sources'][index]
              for r in rounds]
    groups={}; good=defaultdict(int); unknown=defaultdict(lambda:defaultdict(int))
    signals=defaultdict(list)
    def note(pair,step,null):
        row,m=pair
        who=offer_key(row,m)
        groups[who]=gid(pair)
        bit=1<<(step-1)
        if offers is not None and step==n-1:
            proof=(row['oid'],row['order_type'],m['tag'],row['fen']) if null else None
            offers.append((who,groups[who],row['fen'],proof))
        if not null:
            good[who]|=bit
            return
        token=(row['oid'],row['order_type'],m['tag'],row['fen'])
        unknown[who][token]|=bit
        for read in ((0,1) if step==1 else (step,)):
            signals[who,token].append(sessions[read].get(row['oid']))
    for pair in ready:note(pair,1,False)
    for pair in unresolved:note(pair,1,True)
    for step,p in enumerate(pages[2:],2):
        for row,m in paired.by_order(p):
            if offer_key(row,m) not in groups or base(row,m):continue
            blockers=windowproof.missing(row,m)&~PROFILE
            if not blockers:note((row,m),step,False)
            elif blockers==EXPIRY and row['expiry']==NULL:note((row,m),step,True)
    # Merchandise, account, profile, shop, terms and price all have to agree
    # before one proof could cover several reads of the same null order.
    def lane(direct):
        costs={};clues=set();colliding=set();null_orders=0;survivors=set()
        for who,group in groups.items():
            if direct and who[3]!='linked':continue
            explicit=good[who]
            cost=cover(explicit,unknown[who].values(),full)
            if cost is None:continue
            costs[group]=min(costs.get(group,cost),cost)
            if explicit==full:continue
            candidate=explicit
            for token,mask in unknown[who].items():
                if not mask&~explicit:continue
                null_orders+=1
                if mask==full:survivors.add(group)
                if controls_seen is None:continue
                known,negative=controls_seen
                obs=signals[who,token]
                if any(a and a[3] in known for a in obs):colliding.add((who,token))
                if not all(obs) or len({s[4] for s in obs})!=1:continue
                if any(s[1] not in (0,1) or s[2] not in (0,1) for s in obs):continue
                if (all(s[1]==1 for s in obs) and 'api' not in negative or
                    all(s[2]==1 for s in obs) and 'duration' not in negative):
                    candidate|=mask
            if candidate==full:clues.add(group)
        explicit_groups={k for k,v in costs.items() if v==0}
        best=sorted(costs.values())[:5]
        return dict(explicit=len(explicit_groups),all_null_ceiling=len(costs),
            still_short=max(0,5-len(costs)),minimum_order_proofs=sum(best) if len(best)==5 else None,
            same_null_order_all_reads_only_extra=len(survivors-explicit_groups),
            relevant_unresolved_order_terms=null_orders,
            with_unverified_literal_ceiling=len(explicit_groups|clues) if controls_seen is not None else None,
            proxy_also_has_finite_expiry=len(colliding) if controls_seen is not None else None)
    return dict(direct=lane(True),mapped=lane(False))


def summarize(rounds,measured,pages,negative):
    out=dict(through=('B2','C','D')[len(rounds)-2],measured=measured,
             source_probe=negative is not None,verified_lifetime_from_null=0,
             contradicted_literal_rules=sorted(negative[1]) if negative is not None else None)
    if not measured:return out
    for label in ('direct','mapped'):
        items=[p[label] for p in pages]
        costs=[p['minimum_order_proofs'] for p in items]
        out[label]=dict(by_product=items,
           still_short_if_all_null=sum(p['still_short'] for p in items),
           minimum_order_proofs_for_20=None if None in costs else sum(costs),
           slots_with_explicit_expiry=sum(min(p['explicit'],5) for p in items),
           slots_if_all_null=sum(min(p['all_null_ceiling'],5) for p in items),
           slots_if_unverified_literals_only=(sum(min(p['with_unverified_literal_ceiling'],5)
              for p in items) if negative is not None else None))
    return out
