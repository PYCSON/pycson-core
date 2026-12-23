from batch38 import *
def rerun(arg):
    stem,g=arg
    banned=set(get('original' if stem=='market' else 'prior_later')['prior'][g].values())
    an=plans('replay_market')[g]
    d=load(ROOT/'seed37.gz')[g]
    assert len(d['ref']['cash'])==10
    assert abs(an['ask']-sum(d['d'][i][0]/1000 for i in d['ref']['cash']))<1e-8
    if g=='Cla_Normal':r=get('spent_'+stem)['r']
    else:
        a=[x for x in fetch(g,stem) if independent(x) and x.asset not in banned]
        r=solve(a,public(get(stem)['top']),up=70170,down=63659,positive=True,nodes=70000,guard=500,regional_limit=20000)
        r.pop('missing_quotes')
    r['taken']=len(banned)
    r['overlap']=len(set(plans(stem)[g]['ids'])&banned)
    print(stem,g,r['taken'],r['overlap'],r['status'],r['upper_usd'],flush=True)
    assert r['status']in ('OPTIMAL_PRICED','NO_POSITIVE_PRICED')
    dump('removed_'+stem+'_'+g,r)
def run():
    with ProcessPoolExecutor(max_workers=2) as pool:list(pool.map(rerun,[(x,g)for x in ('later','market') for g in reversed(list(plans(x)))]))
if __name__=='__main__':run()
