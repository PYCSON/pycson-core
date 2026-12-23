from certify38 import *
def check(g):
    a=[x for x in fetch(g,'later') if independent(x)]
    net=QFX*.995;down=math.floor((1-net)*1e6)
    r=solve(a,public(get('later')['top']),up=UP,down=down,guard=500,positive=True,nodes=120000,regional_limit=50000)
    r.pop('missing_quotes')
    assert r['status'] in ('OPTIMAL_PRICED','NO_POSITIVE_PRICED')
    print(g,r['upper_usd'],flush=True)
    dump('full50_'+g,r)
if __name__=='__main__':
    for g in ['Res_Normal','Cla_Normal']:check(g)
