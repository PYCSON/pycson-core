from search37 import *
sys.path.insert(0,str(LAB.parent/'app'))
from econ38 import *
GROUPS=['Cla_Normal','Mil_Normal','Res_Normal','Cla_ST','Mil_ST','Res_ST','Ind_Normal','Con_Normal']
def examine38(args):
    s,g=args; q=public(get(s)['top'])
    a={x.asset:x for x in fetch(g,s)if safe(x,'all')};o={}
    policies=['one','away']
    if g=='Cla_Normal':policies=['one','line','away','all']
    for policy in policies:
        if policy=='away' and g not in ('Cla_Normal','Res_Normal','Mil_Normal','Ind_Normal'):continue
        if policy=='away' and g!='Cla_Normal' and o['one']['ub']<=-float(FIX):continue
        if policy=='all' and not any(old(x)for x in a.values()):o[policy]=o['one'];continue
        pool={i:x for i,x in a.items()if safe(x,policy)}
        if policy=='away' and o['one']['p'] and set(o['one']['p']['d'])<=set(pool):
            r=dict(o['one'],n=len(pool))
        else:r=best(pool,q,positive=g not in ('Cla_Normal','Mil_Normal','Res_Normal'))
        o[policy]=r
        print(s,g,policy,r['n'],r['status'],round(r['ub'],6)if r['ub']is not None else None,r['p']and(round(r['p']['ev'],6),r['p']['label']),flush=True)
        dump('eval38_'+s+'_'+g,o)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3)as pool:list(pool.map(examine38,[(s,g)for s in sys.argv[1:]for g in GROUPS]))
