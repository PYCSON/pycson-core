"""Make audit-friendly aggregates and three paper scenarios. Never export IDs."""
from week313 import *
def profile(key,d):
    k=key[0];y=d[key]['best'];rows=[];ten=[];offers=get('venue313')['lis']
    for j,(n,w,p,m)in enumerate(y['inputs']):
        x=item('manual',str(j+1),str(j+1),n,w,p);ten.append((x,m))
        _,_,a,b=I[unpack(n)[0]]
        rows.append([n,round(float(w),7),p/1000,m,float(a/100),float(b/100),offers.get(n,0)/1000])
    nets=[];receipts=[]
    for r in (1,2,3):
        check=net(ten,public(pricebook(k,r)))
        nets.append(check['net']);receipts.append(check['gross']*float(R)*.98)
    assert abs(nets[2]-y['net'])<1e-6
    norm=sum(x.w for x,m in ten)
    l,h=next((l,h)for l,h,table in windows('Cla',False,public(pricebook(k,3)),{x.col for x,m in ten})if l<norm<h)
    return dict(label=y['label'],rows=rows,profits=nets,receipts=receipts,peak=y['peak'],risk=y['risk'],
        ask=y['ask'],bounds=[float(l),float(h)],outs=y['outputs'],maxask=(receipts[-1]-float(FIX)-(len(y['spent'])-1)*EXTRA_FIXED)/float(A))
def mp9(pr):
    others=[x for x in pr['rows']if not x[0].startswith('MP9')]
    w=sum((x[1]-x[4])/(x[5]-x[4])for x in others)
    def v(total):
        return pr['receipts'][2]-charge({'M':89.844,'W':3.087,'new':total})
    lo=0;hi=20
    for j in range(60):
        mid=(lo+hi)/2
        if v(mid)>0:lo=mid
        else:hi=mid
    return dict(sumWearMax=pr['bounds'][1]-w,usdMax=lo,cnyMax=lo*4.351/.6487,lis=v(3*3.34))
def aggregate():
    sol=get('solve313');hist=get('sales313');z=get('week313')
    v=get('venue313');sing=get('single313');more=get('expand313')
    prof=[profile(k,sol)for k in ['C3None6','D3None6','D3None6z']]
    a=get('depth312C')['2']['B90-all'];inputs=anchor();rows={}
    for c in 'CD':
        data=list(src312(c,G));cheap=[float(w)for i,n,w,p,q,r in data if n.startswith(FAL+' (')and 0<q<=15000 and r>=90]
        have={(n,w) for i,n,w,p,q,r in data}
        rows[c]=dict(start=meta(c)['first'],end=meta(c)['end'],cheap=len(cheap),minwear=min(cheap),same6=sum((n,w)in have for n,w,p,m in inputs if n.startswith(FAL)),count=meta(c)['counts'])
    fal=hist['M4A4 | Falak (Battle-Scarred)'];recent=during(fal,END-7*DAY,END)
    stats={}
    for key,o in z.items():
        stats[key]={}
        for m in ['q25','median','first']:
            allw=[r[m]for r in o['weeks']if r[m]]
            filled=[r['fixed']for r in allw if r['complete']]
            capped=[r['capped']for r in allw if 'capped'in r]
            stats[key][m]=dict(tested=len(allw),filled=len(filled),pos=sum(x>0 for x in filled),best=max(filled,default=None),
                capped=len(capped),survived=sum(x>0 for x in capped),bestc=max(capped,default=None))
        both=[(r['first']['ask'],r['q25']['ask'])for r in o['weeks'] if all(r[m] and r[m]['complete']for m in ('first','q25'))]
        stats[key]['paired']=[len(both),sum(p>q for p,q in both),median(p-q for p,q in both)if both else None]
    return dict(version='3.13',panels=rows,profiles=prof,third={k:[v['upper'],v['best']and v['best']['net'],v['solves']]for k,v in sol.items()},
       screens={g:dict(**sing[g],old=more[g]['before'],fantasy=more[g]['after'])for g in GROUPS},
       depth=dict(legacy=a['same'][2],example=mp9(prof[0])),history=dict(names=len(hist),records=sum(len(v['sales'])for v in hist.values()),recent=len(recent),
           below=sum(p<=14965 for t,p in recent),by_week={k: [r['q25']for r in o['weeks']]for k,o in z.items() if k.startswith(('C3','D3'))},statistics=stats),
       venues=dict(lis=len(v['lis']),store=len(v['store']),steam=len(v['aud']),bs=sum(w>=.45 for p,w in v['aud']),steamMin=min(p for p,w in v['aud'] if w>=.45)/100))
if __name__=='__main__':
    z=aggregate()
    (LAB.parent/'aggregate313.json').write_text(json.dumps(z,ensure_ascii=False,indent=1,allow_nan=False)+'\n',encoding='utf8')
    print(z['depth'],z['venues'])
    for p in z['profiles']:print(p['label'],p['maxask'],p['profits'],p['risk'])
    for k,y in z['history']['statistics'].items():print(k,y['q25'],y['paired'])
