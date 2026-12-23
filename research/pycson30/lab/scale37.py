from search37 import *
def run(stem='market'):
    g='Cla_Normal';a={x.asset:x for x in fetch(g,stem)if independent(x)}
    q=public(get(stem)['top']);out={}
    for n in ([1,5,50,10] if stem=='market'else [0]):
        pool=list(byname(a,n).values() if n else a.values())
        r=solve(pool,q,guard=500,nodes=125000,regional_limit=36000,up=70170,down=63659)
        r.pop('missing_quotes')
        print(stem,n,len(pool),r['status'],r['best']and r['best']['ev_usd']-1.35,r['upper_usd']-1.35,flush=True)
        out[str(n)]=r;dump('scale_'+stem,out)
if __name__=='__main__':run(sys.argv[1] if len(sys.argv)>1 else 'market')
