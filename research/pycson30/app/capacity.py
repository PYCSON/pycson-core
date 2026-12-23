from front35 import *
def capacity(ps,active):
    scale=10**9
    def single(v):
        counts=Counter(active[i].col for i in v['ids'])
        cash=[]
        for h in v['out']:
            k=round(h['p']*1800)
            cash.append(tuple(k*936341*p for p in (h['q']+[0])[1:3]))
        a,b=zip(*cash)
        lim=min(((4*sum(a)-max(a))*94-1)//(392*1030000*1800),(sum(b)-1)//(1030000*1800))
        assert lim>=sum(active[i].price for i in v['ids'])
        return counts,lim,math.ceil(v['cell'][1]*scale)+1
    pool=defaultdict(list)
    for i,x in active.items():pool[x.col].append((x.price,int(x.w*scale)))
    pairs=[(s,t)for s,t in combinations_with_replacement(map(single,ps),2)]
    @lru_cache(None)
    def cheapest(c,k,b):
        r=nsmallest(k,(p*scale+b*w for p,w in pool[c]))
        return sum(r)if len(r)==k else 10**25
    @lru_cache(None)
    def minwear(c,k,limit):
        cheap=defaultdict(list)
        for p,w in pool[c]:
            if p<=limit:cheap[p].append(w)
        dp=[{0:0}]+[{}for _ in range(k)]
        for p,bucket in sorted(cheap.items()):
            for w in nsmallest(k,bucket):
                for j in reversed(range(k)):
                    for m,v in dp[j].items():
                        if m+p<=limit and dp[j+1].get(m+p,11**20)>v+w:dp[j+1][m+p]=v+w
        return dp[k]
    def bound(r,limit):
        base={c:cheapest(c,k,0)//scale for c,k in r.items()}
        spare=limit-sum(base.values());dp={0:0}
        for c,k in r.items():
            z={}
            for p,w in minwear(c,k,base[c]+spare).items():
                for m,u in dp.items():
                    if p+m<=limit and z.get(p+m,11**20)>w+u:z[p+m]=w+u
            dp=z
        return min(dp.values(),default=11**20)
    slacks=[];open_cases=[];by_dp=0
    for (c,p,W),(d,q,V) in pairs:
        r=c+d
        def cost(m):return sum(cheapest(i,k,m)for i,k in r.items())-m*(W+V)-(p+q)*scale
        # Integer slope b gives a lower bound on the additional spend, even if the search stops.
        l,h=0,16384
        while h-l>1:
            j=(l+h)//2
            if cost(j)>cost(j+1):h=j
            else:l=j
        slacks.append(max(cost(l),cost(h)))
        if slacks[-1]<=0:
            if bound(r,p+q)>W+V:by_dp+=1
            else:open_cases.append((dict(c),dict(d),p,q,W,V))
    return {'dp':by_dp,'open':open_cases,'n':len(pairs),'ruled_out':sum(v>0 for v in slacks),'minimum':min(slacks)/scale}
