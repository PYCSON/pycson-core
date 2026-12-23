from certify38 import *
def examine(cut):
    key='vol'+str(cut)+'_Res_Normal'
    w=get('W_'+key)
    a=material(w['d']); y=get('lp_'+key)
    net=QFX*(1-cut/10000);down=math.floor((1-net)*1e6)
    q=public(get('later')['top']);tests=[]
    def best(ex):
        r=solve([x for i,x in a.items()if i not in ex],q,up=UP,down=down,guard=500,positive=True,nodes=80000,regional_limit=30000)
        return r['upper_usd'],([x['asset'] for x in r['best']['inputs']]if r['best']else [])
    first,ids=best(set());print(key,'solo',first,flush=True)
    for i in sorted(ids,key=lambda i:-y.get(i,0)):
        alt,more=best({i});print(key,i,alt,flush=True)
        tests.append([i,alt])
        if alt<=0:break
    dump('core_'+key,dict(first=first,tests=tests))
    if tests and tests[-1][1]==0:
        i=tests[-1][0]
        rows=[x for x in fetch('Res_Normal','later') if independent(x) and x.asset!=i]
        r=solve(rows,q,up=UP,down=down,guard=500,positive=True,nodes=120000,regional_limit=50000)
        r.pop('missing_quotes')
        assert r['upper_usd']==0
        dump('pivot_'+key,dict(removed=i,check=r))
        print('pivot verified',key,flush=True)
if __name__=='__main__':
    for c in [0]:
        for _ in range(300):
            if (LAB/('lp_vol'+str(c)+'_Res_Normal.gz')).exists():break
            time.sleep(1)
        examine(c)
