"""Same universe, same price rule. Restrict the number of listings per exact market name."""
from batch38 import *
def match(s):
    g='Cla_Normal'
    pool={x.asset:x for x in fetch(g,s) if independent(x)}
    top=get(s)['top'];stats=[]
    for n in (10,50):
        sub=byname(pool,n)
        r=optimum(sub,top,up=70170,down=63659,nodes=300000)
        if r['status']!='OPTIMAL_PRICED':
            r=solve(list(sub.values()),public(top),up=70170,down=63659,guard=500,nodes=300000,regional_limit=110000)
            r.pop('missing_quotes')
        assert r['status']=='OPTIMAL_PRICED',r['status']
        stats.append([n,len(sub),r['upper_usd']-1.35])
    stats.append([0,len(pool),plans(s)[g]['score']-1.35])
    assert stats[2][2]+1e-8>=stats[1][2] and stats[1][2]+1e-8>=stats[0][2]
    dump('bench_'+s,stats);print(s,stats,flush=True)
if __name__=='__main__':
    for s in STEMS: match(s)
