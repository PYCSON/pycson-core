from public38 import *
from reverse38 import *
def radar(args):
    s,g=args
    ev=get('eval38_'+s+'_'+g);u={x.asset:x for x in fetch(g,s)if safe(x)}
    q=public(get(s)['top'])
    paths=['one','away'] if g!='Cla_Normal' else ['one','line','away']
    for k in paths:
        a={i:x for i,x in u.items()if safe(x,k)}
        starts=[z['p']['d']for z in ev.values()if z['p']]
        v,stats=scan(a,q,starts,limit=0)
        out=[];ct=Counter()
        for z in v:
            if ct[z['c']]>=20:continue
            ct[z['c']]+=1;out.append(z)
            if z['slot']:
                p=report([a[i]for i in z['ids']+[z['slot']]],q)
                assert abs(p['gross']-z['raw'])<1e-7 and abs(p['ask']-(z['price']+z['locked'])/1000)<1e-7
                assert val(p['gross'],(z['cap']+z['locked'])/1000,200)>=1-1e-7 and val(p['gross'],(z['cap']+1+z['locked'])/1000,200)<1+1e-7
        d={i:[a[i].price,a[i].full,a[i].raw]for z in out for i in z['ids']+[z['slot']]if i}
        print(s,g,k,stats,len(ct),[(z['c'],z['price'],z['cap'],z['exit_ok'])for z in out[:2]],flush=True)
        dump('radar_'+s+'_'+g+'_'+k,dict(stats=stats,menu=out,d=d))
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3)as pool:list(pool.map(radar,[(s,g)for s in sys.argv[1:] for g in GROUPS]))
