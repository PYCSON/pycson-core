"""Local negative evidence only. No prices, keys or alias tables across sessions."""
from collections import Counter,defaultdict
from itertools import pairwise
import bands,exposure,windowproof

class Union:
    def __init__(self):
        self.parent={}
    def find(self,u):
        p=self.parent
        p.setdefault(u,u)
        while u!=p[u]:
            p[u]=p[p[u]]
            u=p[u]
        return u
    def join(self,u,v):
        self.parent[self.find(u)]=self.find(v)

class Links:
    """All edges from responses already seen. Never get an extra bid from a link."""
    def __init__(self,rounds):
        mapped=Union()
        combined=Union()
        users=set()
        shops=defaultdict(set)
        tags=defaultdict(set)
        profiles=defaultdict(set)
        outer=defaultdict(set)
        seen=present=0
        for rnd in rounds:
            for p in rnd['pages']:
                for r,m in zip(p['diagnostic']['rows'],p['paired'],strict=True):
                    u,v=r['user'],m['profile']
                    if not u or not v:continue
                    users.add(u)
                    profiles[v].add(u);outer[u].add(v)
                    mapped.join(u,v);combined.join(u,v)
                    seen+=1
                    k=m.get('shop')
                    if k:
                        present+=1
                        # Shops have their own namespace, even for numerically equal IDs.
                        combined.join(u,('shop',k))
                        shops[k].add(u);tags[u].add(k)
        self.account={u:mapped.find(u) for u in users}
        self.group={u:combined.find(u) for u in users}
        self.split={u for u in users if len(tags[u])>1}
        self.stats=dict(raw_keys=len(users),profile_keys=len(profiles),
            shared_profiles=sum(len(s)>1 for s in profiles.values()),
            split_raw_keys=sum(len(s)>1 for s in outer.values()),
            mapped_groups=len(set(self.account.values())),with_shop_groups=len(set(self.group.values())),
            rows_with_profile=seen,rows_with_shop=present,shared_shop_tags=sum(len(s)>1 for s in shops.values()),
            shop_changes_or_conflicts=len(self.split),independent_control_verified=False)

    def reduce(self,books):
        # Input sorted by descending price after all original admission tests.
        # Max per account, then max per group, equals max over admitted group rows.
        result=[]
        for book in books:
            groups={}
            for r,m in book:
                groups.setdefault(self.group[r['user']],(r,m))
            result.append(list(groups.values()))
        return result

    def covered(self,books):
        return bool(books and min(map(len,books))>=5 and
            all(m.get('shop') and r['user'] not in self.split for book in books for r,m in book))

    def bound(self,rnd,eligible,by_order,at=None):
        """Same wear, distinct groups per product. Conflicts may enter count-only
        scenarios, never a ranking. No mixing of evidence from two orders."""
        base=bands.bounds(exposure.PR)
        maps=bands.mapping(exposure.PR)
        edges=set(base);pages=[]
        for page in rnd['pages']:
            rows=[]
            for r,m in by_order(page):
                if not eligible(r,m,set()):continue
                span=bands.intersection(r['cond'],maps[page['goods']],base)
                if not span:continue
                edges.update(span)
                rows.append((*span,r['user'],windowproof.missing(r,m) in (0,4)))
            pages.append(rows)
        best={}
        for a,z in pairwise(sorted(edges)):
            if at is not None and not a<=at<z:continue
            active=[[(u,ok) for l,h,u,ok in page if l<=a<h] for page in pages]
            views=dict(raw=[len({u for u,_ in p}) for p in active],
                profiles=[len({self.account[u] for u,_ in p}) for p in active],
                with_shop=[len({self.group[u] for u,_ in p}) for p in active],
                all_nonidentity_checks=[len({self.group[u] for u,ok in p if ok}) for p in active])
            for name,depth in views.items():
                gaps=[max(0,5-d) for d in depth]
                score=(sum(gaps),max(gaps),a)
                if name not in best or score<best[name][0]:
                    best[name]=(score,dict(x_ge=str(a),x_lt=str(z),depth=depth,
                        missing=score[0],raw_same_band=views['raw']))
        return {name:v for name,(_,v) in best.items()}
