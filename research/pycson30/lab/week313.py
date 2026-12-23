"""Seven-day price screen. Trades observed on another venue are neither
quotes nor confirmed tradable items. They lack wear and unique material IDs.
Never propagate a printed sale into the actual optimizer."""
from solve313 import *
from bisect import bisect_left
from statistics import median
from datetime import timedelta
ZONE=timezone(timedelta(hours=8));DAY=86400
END=int(datetime(2026,12,23,tzinfo=ZONE).timestamp())
def date(t):return str(datetime.fromtimestamp(t,ZONE).date())
def during(r,a,b):
    assert b<=int(r['asof'])
    q=r['sales']
    return q[bisect_left(q,[a]):bisect_left(q,[b])]
def eligible(r,a):return bool(r['sales'])and r['sales'][0][0]<a
def purchase(hist,needs,t,policy):
    stop=t+(1 if policy=='first'else 7)*DAY
    picked=[];limits={};fills={}
    for n,num in needs.items():
        h=hist[n]
        if not eligible(h,t-7*DAY):return None
        earlier=sorted(v for _,v in during(h,t-7*DAY,t))
        if len(earlier)<7:return None
        lim=earlier[(len(earlier)-1)//(4 if policy=='q25'else 2)]
        limits[n]=lim
        last=None;cnt=0
        for stamp,v in during(h,t,stop):
            if stamp//3600==last or (policy!='first'and v>lim):continue
            last=stamp//3600;cnt+=1;picked.append((stamp,v))
            if cnt==num:break
        fills[n]=cnt
    ask=sum(p for _,p in picked)/1000
    carry=(sum(p*.001*1.07017*(t+7*DAY-s)/DAY for s,p in picked)+(.35*(t+7*DAY-min(s for s,p in picked))/DAY if picked else 0))*.05/365
    total=charge({'M':ask},carry)if picked else 0
    return dict(start=date(t),count=len(picked),ask=ask,carry=carry,funded=total,complete=len(picked)==10)
def week(hist,needs,outs,t,policy):
    a=purchase(hist,needs,t,policy)
    if a is None or not a['complete']:return a
    a['fixed']=sum(p*v for n,p,v in outs)/1000*float(R)*.98-a['funded']
    # Liquidation proxy at week close plus 14 days. Require at least
    # 3 sales in the trailing 72 h per outcome, with complete history.
    end=t+21*DAY
    if end>END:return a
    total=0
    for n,p,cap in outs:
        if n not in hist or not eligible(hist[n],end-3*DAY):return a
        sold=during(hist[n],end-3*DAY,end)
        if len(sold)<3:return a
        total+=p*min(cap,median(q for _,q in sold))
    a['capped']=total/1000*float(R)*.98-a['funded']
    return a
def recipes():
    for k in ['C3None6','D3None6','D3None6z']:
        z=get('solve313')[k]['best']
        yield k,Counter(n for n,*_ in z['inputs']),z['outputs'],z['net']
    for g in GROUPS:
        s=get('screen312_C_'+g)
        x=max((s[m+'-zero']for m in ['B90','W0','M90']),key=lambda x:x['cash'])
        need=Counter(n for i,n,*_ in src312('C',g)if i in x['ids'])
        assert sum(need.values())==10 and not any(n.startswith(FAL)for n in need)
        yield g,need,x['outcomes'],x['cash']
def simulation():
    hist=get('sales313');results={}
    for k,needs,outs,base in recipes():
        weeks=[]
        for w in range(8,0,-1):
            t=END-w*7*DAY
            weeks.append({m:week(hist,needs,outs,t,m)for m in ('first','q25','median')})
        results[k]=dict(weeks=weeks,needs=dict(needs),base=base,outs=outs)
        print(k,[(len(q:=[x[m]for x in weeks if x[m]]),len(a:=[r['fixed']for r in q if r['complete']]),sum(v>0 for v in a),round(max(a,default=-100),3),len(b:=[r['capped'] for r in q if 'capped'in r]),sum(v>0 for v in b))for m in ('first','q25','median')],flush=True)
    dump('week313',results)
if __name__=='__main__':simulation()
