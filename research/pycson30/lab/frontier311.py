"""Find the first discount on a 0.5 pp ladder and verify doubtful cases.
The discount is hypothetical. Total price paid for each winning basket is repriced."""
from trigger311 import *
from tight310 import prove
def close311(s,g,cap,bps,only,target=0):
    cut,cells,needed=sieved(s,g,cap,bps,only,target)
    data={int(i):x for i,x in obtain(s,g,set(map(str,needed))).items()}
    w={i:int(x.w*D)for i,x in data.items()};cols={i:x.col for i,x in data.items()}
    out=dict(cells=len(cells),before=len(needed),left=0,flag='no',top=None,steps=0)
    for j,l,h,u,old in sorted(cells,key=lambda b:-b[3]):
        a=refine(old,l,h,w,cols,cap,cut)
        if not a:continue
        out['left']+=1
        if len(a)>=850:
            out['flag']='open';continue
        rows=[(i,cols[i],w[i],10*x-cut,int(cols[i]==CORE))for i,x in a.items()]
        for j0 in range(cap+1):
            verdict,ids,steps=prove(rows,l,h,j0,maxsteps=350000)
            out['steps']+=steps
            if verdict=='none':continue
            out['flag']='open'
            if not ids:continue
            p=price311([data[i]for i in ids],public(get(s)['top']),('low'if bps<0 else 'std')+str(cap))
            if not p:continue
            delta=changed(s,g)
            basis=sum(data[i].price for i in ids if not only or i in delta)/1000
            pay=p['ask']-basis*max(0,bps)/10000
            line=p['ev']if bps<0 else val(p['gross'],pay,200)
            if line>target:
                p.update(line=line,basis=basis,discount=bps,changed=len(set(ids)&delta))
                out.update(flag='yes',top=p)
                return out
    return out

def front(s):
    z=get('refine311_'+s)
    for g,res in z.items():
        def solve(k):
            if k.startswith('low'):cap=int(k[3:]);bps=-1
            else:cap=0;bps=int(k[6:]if k.startswith('change')else k[1:])
            only=k.startswith('change')
            if k not in res:res[k]=scenario(s,g,cap,bps,only)
            if res[k]['flag']=='open':res[k]=close311(s,g,cap,bps,only)
            return res[k]['flag']
        for k in list(res):solve(k)
        if 'd800' in res:
            if res['d800']['flag']!='no':
                for n in (750,700,650,600,550):
                    if solve('d'+str(n))=='no':break
            elif res['d900']['flag']!='no':solve('d850')
            elif res['d1000']['flag']!='no':solve('d950')
        print(s,g,' '.join(k+':'+str(round(r['top']['line'],4)if r['top']else r['flag'])for k,r in res.items()),flush=True)
    dump('front311_'+s,z)
if __name__=='__main__':
    for s in sys.argv[1:]:front(s)
