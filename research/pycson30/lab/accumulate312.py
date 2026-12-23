"""Exploratory adaptive inventory simulation. Pin 3/6 early items, reoptimize
the outstanding slots against the current panel without future quotes."""
from track312 import *
def solve_at(c,g,ix,held,kind):
    path=WORK/(c+'pinned312_'+g+'.txt')
    def stream():
        yield from ((j,*v)for j,v in held.items())
        for i,n,w,p,q,r in src312(c,g):
            j=ix[i]
            if j and j not in held:
                assert r<=100
                yield j,n,w,p,q,r
    top=get('pair312'+c)['top']
    with path.open('w')as h:write312(h,g,top,stream())
    mode='H90'if kind=='all'else'P90'
    raw=native(path,[mode]);ids=set(next(iter(raw.values()))[2])
    prices={i:v for i,*v in stream()if i in ids}
    pick=evaluate312(raw,prices,public(top))[mode+'-'+kind]
    if ids:assert set(held)<=ids
    return pick,prices
def take(prices,held,ids,count):
    def weight(j):
        n,w,p,q,r=prices[j]
        return (q-p if p and q and r>=90 else 0,j)
    for j in sorted((i for i in ids if i not in held),key=weight)[:count]:
        n,w,p,q,r=prices[j]
        amt,v=offer(p,q,r,'B90')
        held[j]=(n,w,amt if v=='W'else 0,amt if v=='M'else 0,101)
def adapt(g):
    idx=get('map312ABC')['indices']
    out={};rows=get('screen312_A_'+g);times=[meta(c)['end']for c in CODES]
    key='all'if g=='Cla_Normal'else'zero'
    first=rows['B90-'+key];wanted=set(first['ids'])
    table={idx['A'][g][i]:v for i,*v in src312('A',g)if i in wanted}
    assert 0 not in table and len(table)==10
    for plan in ['334','64']:
        held={};take(table,held,table,int(plan[0]))
        stages=[0]*len(held);mid=None
        if plan=='334':
            mid,x=solve_at('B',g,idx['B'][g],held,key)
            if 'cash'not in mid:
                out[plan]=dict(missing=7,net=None);continue
            take(x,held,mid['ids'],3);stages.extend([1]*3)
        end,t=solve_at('C',g,idx['C'][g],held,key)
        if 'cash'not in end:
            out[plan]=dict(missing=4,net=None);continue
        take(t,held,end['ids'],4);stages.extend([2]*4)
        r=summarize([held]*10,list(zip(held,stages)),public(get('pair312C')['top']),key,times)
        assert abs(r['net']+r['carry']-end['cash'])<1e-6
        r.update(swapped=len(set(held)-set(table)),mid=mid and mid['cash'],label=end['label'])
        out[plan]=r
    dump('adapt312_'+g,out)
    print(g,out,flush=True)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as pool:list(pool.map(adapt,['Cla_Normal','Cla_ST','Res_ST']))
