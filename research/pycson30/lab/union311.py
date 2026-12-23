"""Linked three-panel upper envelope. A listing temporarily absent can return.
The direct map disallows counting that return as a second item."""
from routes311 import *
UNION='union311'
def merge(g,paths):
    ab,bc,ac=paths
    rows=[];maps=[];overlap=0;merged=0
    parents=[[],[(0,ab)],[(0,ac),(1,bc)]]
    for t,s in enumerate(LIVE311):
        inverse={}
        for previous,link in parents[t]:
            for i,k in enumerate(link):
                if k:
                    if k in inverse:
                        assert inverse[k]==maps[previous][i]
                        if t==2:overlap+=1
                    inverse[k]=maps[previous][i]
        coords=[-1]
        with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
            for row in f:
                j,n,p,w=row.rstrip().split('\t');j=int(j);p=int(p);assert len(coords)==j
                if j in inverse:
                    r=inverse[j];x,y,v=rows[r];assert x==n and v==w
                    rows[r]=(n,min(p,y),w);merged+=1
                else:
                    r=len(rows);rows.append((n,p,w))
                coords.append(r)
        assert len(coords)==len(set(coords))
        maps.append(coords)
    with gzip.open(LAB/(UNION+'_'+g+'.tsv.gz'),'wt',encoding='utf8',compresslevel=2)as out:
        for i,(n,p,w)in enumerate(rows,1):out.write(f'{i}\t{n}\t{p}\t{w}\n')
    return dict(count=len(rows),matched=merged,three=overlap,returns=sum(bool(i)and not ab[k]for k,i in enumerate(ac)))
def union():
    paths=[get('map310_'+k)for k in ('later311','end311','direct311')]
    combined={g:merge(g,[m[g]['to']for m in paths])for g in GROUPS}
    books=[get(s)['top']for s in LIVE311]
    top={n:max(d.get(n,0)for d in books)for n in sorted(set().union(*books))}
    dump(UNION,dict(top=top,summary=combined))
    print('Distinct',sum(x['count']for x in combined.values()),'returned',sum(x['returns']for x in combined.values()),flush=True)
def direct():
    import map310
    def direct_dump(name,z):
        assert name=='map310_end311'
        dump('map310_direct311',z)
    save=map310.dump
    try:
        map310.dump=direct_dump
        map310.join('end311','OP','start311','KL')
    finally:map310.dump=save
if __name__=='__main__':
    if '--direct'in sys.argv:direct()
    union()
