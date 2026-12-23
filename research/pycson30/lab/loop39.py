"""Disjoint input chains at a fixed paired panel. All output bids assumed renewable."""
from deck39 import *
def lineups(s,g='Cla_ST',n=24):
    # Reuse the wear cells. Recompute the integer platform coefficients exactly.
    tier,st=g.split('_');q=public(get(s)['top']);cols=groups(tier)
    specs=[]
    for l,h,v in windows(tier,st=='ST',q,set(cols)):
        specs.append(f'{math.floor(l*10**10)-10} {math.ceil(h*10**10)} {len(v)}')
        for c,(gain,floor) in v.items():
            b=F(gain,1800000)*F(9506,10000)*F(98,100)
            specs.append(f'{cols.index(c)} 0 {math.ceil(b*10**9)} {int(floor*9506*98>=12000*10000*100)}')
    tail='-1\n'+'\n'.join(specs)+'\n'
    with (WORK/(s+'-'+g+'.txt')).open()as f:
        head=next(f);rows={}
        for row in f:
            if row.startswith('-1'):break
            rows[row.split(' ',1)[0]]=row
    raw={}
    with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
        for row in f:
            i,name,p,w=row.strip().split('\t');raw[i]=(name,int(p),w)
    runs=[];fail=None
    for j in range(n):
        res=subprocess.check_output([str(WORK/'sweep39'),'-1'],input=head+''.join(rows.values())+tail,text=True)
        _,u,b,_,*ids=res.split()
        if not ids:fail=int(u)/1e9;break
        t=[item('manual',i,i,raw[i][0],raw[i][2],raw[i][1])for i in ids]
        assert len(set(ids))==10 and max(Counter(x.col for x in t).values())<=6 and all(safe(x,'away')for x in t)
        v=report(t,q)
        a=v['ask'];gross=v['gross'];pv=.9506*.98*gross-1.03*a
        assert -1e-8<=int(b)/1e9-pv<=4e-8 and int(u)>=int(b)
        if pv<=0:fail=int(u)/1e9;break
        for i in ids:del rows[i]
        assert min(x['q'][0]for x in v['out'])*9506*98>=12000*10000*100
        runs.append(dict(ids=ids,ask=round(a*1000),label=v['label'],gross=gross,inc=pv,bound=int(u)/1e9,
            outcomes=[[o['q'][0],round(o['p']*1800)]for o in v['out']]))
    print(s,g,len(runs),[round(x['inc'],3) for x in runs],fail,flush=True)
    dump('loop39_'+s+'_'+g,dict(runs=runs,remaining_upper=fail))
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3)as pool:
        args=[pool.submit(lineups,s)for s in SLICES]
        for f in args:f.result()
