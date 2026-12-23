from search37 import *
def reduce_group(arg):
    stem,g=arg;top=get(stem)['top'];q=public(top);t=time.monotonic()
    rows=[x for x in fetch(g,stem) if independent(x)]
    win=[];r=solve(rows,q,up=70170,down=63659,nodes=1000000,guard=500,positive=True,windows=win)
    pick={x.asset:[x.price,x.full,x.raw] for lo,hi,b,items in win for x,z in items}
    print(stem,g,len(rows),len(win),len(pick),max([len(y[3])for y in win]+[0]),'ub',round(max([z[2] for z in win]+[0]),5),'sec',round(time.monotonic()-t,1),flush=True)
    dump('keep_'+stem+'_'+g,dict(d=pick,raw=len(rows),regions=len(win)))
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as pool:list(pool.map(reduce_group,[(k,g)for k in sys.argv[1:]for g in sorted(get(k)['live'])]))
