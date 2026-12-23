"""Probe pooled low-ticket exits. Each input can be consumed only once.
Unit depth scenario pays only the first realized copy of each outcome."""
from basket312 import *
def bundle(plans):
    spend=Counter();payout=0.;floor=0.;missing={};rows=[]
    for z in plans:
        spend['M']+=z['mspend'];spend['W']+=z['ask']-z['mspend']
        payout+=z['gross'];floor+=min(v for n,p,v in z['outcomes'])/1000
        for n,p,v in z['outcomes']:
            prob,bid=missing.get(n,(1.,v));assert v==bid
            missing[n]=(prob*(1-p),v)
        cost=sum(spend.values())*float(A)+float(FIX)+EXTRA_FIXED*(sum(v>1e-7 for v in spend.values())-1)
        cost+=sum(max(0,5-x*1.03)*COST_MIN for x in spend.values() if x>1e-7)
        one=sum((1-a)*v for a,v in missing.values())/1000
        rows.append(dict(n=len(rows)+1,ask=sum(spend.values()),full=payout*float(R)*.98-cost,
            one=one*float(R)*.98-cost,worst=floor*.9506*.98,mean=payout*.9506*.98,unique=len(missing)))
    return rows
def check(arg):
    code,g=arg;top=get('pair312'+code)['top'];book=public(top)
    path=WORK/(code+'pools312_'+g+'.txt')
    base=WORK/(code+'312_'+g+'.txt')
    if not base.is_file():
        with base.open('w')as f:write312(f,g,top,src312(code,g))
    with base.open()as f:
        header=next(f);lines={}
        for row in f:
            if row.startswith('-1'):break
            lines[int(row.split(' ',1)[0])]=row
        tail=f.read()
    prices={i:v for i,*v in src312(code,g)}
    plans=[];last=None
    for j in range(36):
        with path.open('w')as f:
            f.write(header);f.writelines(lines.values());f.write('-1\n'+tail)
        v=evaluate312(native(path,['L90']),prices,book)['L90-pool']
        last=v['ub']
        if not v.get('ids')or v['before']<=0:break
        for i in v['ids']:del lines[i]
        plans.append(v)
    rows=bundle(plans)
    dump('pool312_'+code+'_'+g,dict(rows=rows,last=last))
    print(code,g,len(rows),rows[-1:] or '-',last,flush=True)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as pool:list(pool.map(check,[(s,g)for s in sys.argv[1:]for g in ('Mil_ST','Mil_Normal')]))
