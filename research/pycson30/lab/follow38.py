from link37 import *
from search37 import *
# Stable identities are compared locally and then replaced by per-pair anonymous aliases.
def index(experiment):
    return {g:get(('net_'+g) if experiment=='market' else ('step_'+experiment+'_'+g)) for g in get(experiment)['live']}
def plans(stem):
    out={}
    for g in sorted(get(stem)['live']):
        if stem in ('market','replay_market'):
            v=get(('net_'if stem=='market'else 'old_')+g)['2']
            if v['upper_usd']<=0:continue
            p=v['p'];spec=dict(p,score=p['ev']+1.35)
        else:
            v=get('step_'+stem+'_'+g);spec=v['p']
        if spec:
            assert v['status']=='OPTIMAL_PRICED'
            out[g]=spec
    return out
def prep(stem,ab,work,watch=None):
    old=load(ROOT/'seed37.gz')
    ref={int(i):(g,j)for g,c in old.items()for j,i in enumerate(c['ref']['cash'])}
    here=defaultdict(dict);prior=defaultdict(dict)
    need={g:set(p['ids']) for g,p in plans(stem).items()} if not watch else None
    for i,g,k,n,p,w,seed,index0 in pair(work,*ab):
        if i in ref:
            cat,j=ref[i];assert cat==g
            prior[g][j]=k
        if (not watch and k in need.get(g,()))or(watch and i in watch):
            here[g][k]=(i,n,p,w,seed,index0)
    return prior,here
def build():
    work=LAB.parent/'work'
    prior,here=prep('market','HI',work)
    watch={i for g,h in here.items()for i,*_ in h.values()}
    memo=defaultdict(dict)
    for g,h in here.items():
        for k,val in h.items():memo[g][k]=[val[1],val[2],val[3]]
    print('known hits',len(watch),{g:len(set(h)&set(prior[g].values())) for g,h in here.items()},flush=True)
    dump('original',dict(prior=prior,base=memo))
    for sec in range(440):
        if (work/'K_counts.json').is_file() and (LAB/'later.gz').is_file():break
        time.sleep(1)
    prior2,then=prep('later','JK',work,watch);forward={}
    for g,h in here.items():
        forward[g]={}
        for k,z in h.items():
            for l,y in then[g].items():
                if z[:2]==y[:2] and z[3:]==y[3:]:
                    forward[g][k]=[l,y[1],y[2],y[3]]
    dump('prior_later',dict(prior=prior2,forward=forward))
    print('retained', {g:len(f) for g,f in forward.items()},flush=True)
def reevaluate(stem):
    g='Cla_Normal';v=get('original' if stem=='market'else 'prior_later')
    old=set(v['prior'][g].values())
    a={x.asset:x for x in fetch(g,stem) if independent(x) and x.asset not in old}
    q=public(get(stem)['top']);r=solve(list(a.values()),q,up=70170,down=63659,nodes=60000,guard=500,regional_limit=20000)
    r.pop('missing_quotes')
    print(stem,len(old),r['status'],r['upper_usd']-1.35,flush=True)
    dump('spent_'+stem,dict(taken=len(old),r=r))
if __name__=='__main__':build()
