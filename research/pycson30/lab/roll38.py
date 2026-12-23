from search37 import *
def solveone(arg):
    stem,g=arg
    data=get(stem);q=public(data['top'])
    a={x.asset:x for x in fetch(g,stem) if independent(x)}
    def one(pool,up=70170,down=63659):
        if len(pool)<10:return dict(status='NO_POSITIVE_PRICED',upper_usd=0,p=None)
        r=solve(pool,q,up=up,down=down,positive=True,guard=500,nodes=50000,regional_limit=18000)
        p=None
        if r['best']:
            ten=[a[u['asset']]for u in r['best']['inputs']]
            z=calc(ten,q)
            cost=sum(x.price for x in ten)/1000;gross=sum(o['p']*o['q'][0]/1000 for o in z['out'])
            score=gross*(1-down/1e6)-cost*(1+up/1e6)
            assert abs(score-r['best']['ev_usd'])<1e-8
            p=dict(label=z['label'],ids=z['ids'],out=z['out'],ask=cost,gross=gross,score=score,
                   inputs=[[x.asset,x.full,x.raw,x.price]for x in ten])
        return dict(p=p,upper_usd=r['upper_usd'] or 0,status=r['status'])
    z=one(list(a.values()))
    print(stem,g,len(a),z['status'],round(z['upper_usd'],6),z['p'] and z['p']['label'][:35],flush=True)
    z['size']=len(a)
    dump('step_'+stem+'_'+g,z)
def run(names):
    tasks=[(s,g)for s in names for g in ['Cla_Normal','Mil_Normal','Res_Normal','Mil_ST','Cla_ST','Res_ST','Con_Normal','Ind_Normal']]
    with ProcessPoolExecutor(max_workers=2)as pool:list(pool.map(solveone,tasks))
if __name__=='__main__':run(sys.argv[1:])
