"""Favourable two-panel union. Relax timestamps, never duplicate linked supply."""
from deck39 import *
def combine(pair):
    s,g=pair
    def stream(panel):
        with gzip.open(LAB/(panel+'_'+g+'.tsv.gz'),'rt',encoding='utf8') as f:
            for r in f:
                i,n,p,w=r.strip().split('\t')
                yield int(i),n,int(p),w
    mp=get('map39_future39')[g]['to']
    by={i:(n,p,w) for i,n,p,w in stream('future39')}
    n2=len(by);extra=0;linked=0
    for i,n,p,w in stream('market39'):
        j=mp[i]
        if j:
            a,b,c=by[j]
            assert a==n and c==w
            by[j]=(n,min(p,b),w);linked+=1
        else:
            extra+=1;by[n2+extra]=(n,p,w)
    assert linked==get('map39_future39')[g]['ok']
    with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'wt',encoding='utf8',compresslevel=2)as f:
        for i,(n,p,w)in by.items():f.write(f'{i}\t{n}\t{p}\t{w}\n')
    prep(pair)
    return len(by)
if __name__=='__main__':
    a,b=(get(s)['top']for s in ('market39','future39'))
    top={n:max(a.get(n,0),b.get(n,0))for n in sorted(a.keys()|b.keys())}
    dump('union39',{'top':top})
    with ProcessPoolExecutor(max_workers=3)as pool:
        counts=list(pool.map(combine,[('union39',g)for g in GROUPS]))
    print('distinct',sum(counts))
