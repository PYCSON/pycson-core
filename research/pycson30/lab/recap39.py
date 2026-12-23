from cert39 import market,check
from deck39 import *
from reverse38 import threshold
import json
def replay(chain,n):
    # Exact outcome tree. Stop if the next ten cannot be funded.
    initial=F(103*chain[0]['ask'],100000)
    spent=F(1039,1000)*initial+F(35,100)
    terms=[];seen=set();reach=[F(0)]*n
    for row in chain[:n]:
        assert not seen.intersection(row['ids'])and len(set(row['ids']))==10
        seen.update(row['ids'])
    def walk(j,b,p):
        if j==n or b<F(103*chain[j]['ask'],100000):
            assert b>=12
            terms.append((p,(b*F(985,1000)-1)*FX-spent*(1+j*F(14,7300))));return
        reach[j]+=p
        v=chain[j];assert sum(w for _,w in v['outcomes'])==1800
        for price,w in v['outcomes']:
            walk(j+1,b-F(103*v['ask'],100000)+F(price*9506*98,10**9),p*F(w,1800))
    walk(0,initial,F(1))
    assert sum(p for p,x in terms)==1
    return dict(start=float(initial),reach=list(map(float,reach)),net=float(sum(p*x for p,x in terms)),loss=float(sum(p for p,x in terms if x<0)))
def summary():
    d={};tests=defaultdict(list);panel_rows=[]
    for s in SLICES:
        data=get(s);info=list(data['info'].values())
        t=[(stamp(x['t'])+timedelta(hours=8)).strftime('%H:%M:%S')for x in info]
        asset=sum(data['live'].values())
        panel_rows.append(dict(name=s,t=t,assets=asset,valid=len(data['top'])))
        for g in GROUPS:
            a=get('checkbound39_'+s+'_'+g);d[s,g]=a
            for k,r in a.items():tests[k].append(r)
    scat={}
    for k,rows in tests.items():
        scat[k]=dict(cases=len(rows),positive=sum(x.get('net',0)>0 for x in rows),best=max(x['net']for x in rows if 'net'in x),
            pending=sum(x['upper']>0 and x.get('net',0)<=0 for x in rows if x['upper']is not None),upper=max(x['upper']for x in rows if x['upper']is not None))
    trace=[];cert={}
    for s in SLICES+['union39']:
        g='Cla_ST'
        if s in ('future39','union39'):
            cert[s]={u:check(market(s,u),get('rent39_'+s+'_'+u))for u in GROUPS}
            assert all(not b['pay'] for u,b in cert[s].items()if u!=g)
            proof=cert[s][g]
        else:proof=check(market(s),get('rent39_'+s+'_'+g))
        r=get('loop39_'+s+'_'+g)
        seq=r['runs'];ev=[replay(seq,k+1)for k in range(min(4,len(seq)))]
        assert sum(x['inc']for x in seq)<=proof['pay']+1e-7
        trace.append(dict(s=s,proof=proof,flow=ev,runs=[{k:v for k,v in y.items()if k!='ids'}for y in seq],remaining=r['remaining_upper']))
    mp=get('map39_future39');fresh={k:sum(len(x[k]) for x in mp.values())for k in ['new','cuts']}
    fresh.update(linked=sum(x['ok']for x in mp.values()),gone=sum(x==0 for v in mp.values()for x in v['to'][1:]))
    hist=[];main=[]
    for g in GROUPS:
        q=public(get('future39')['top']);old=get('sweep39_market39_'+g)['cash']
        assert old['ten']==d['market39',g]['cash']['ten']
        ids=old['ten'];lookup={str(mp[g]['to'][int(i)]):v for i,v in ids.items()} 
        t=[]
        with gzip.open(LAB/('future39_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
            for row in f:
                i,n,p,w=row.strip().split('\t')
                if i in lookup:
                    assert lookup[i][1:]==[n,w];t.append(item('manual',i,i,n,w,int(p)))
        after=None
        if len(t)==10 and evaluate(t,q):
            rv=report(t,q)
            if min(o['q'][0] for o in rv['out'])*9506*98>=12000*10000*100:after=rv['extra']
        x=d['future39',g]
        best=max((v for k,v in x.items()if k in ('cash','oneNew') and 'net'in v),key=lambda v:v['net'])
        hist.append(dict(g=g,remain=len(t),before=old['net'],follow=after,refit=best['net'],bound=x['cash']['upper'],other=x['other0']['upper'],fresh=x['fresh10']['upper']))
        if g=='Cla_ST':
            for k in ['cash','oneNew','cut10','other0']:
                v=x[k];a=v['ask'];b=v['gross']
                p=report([item('manual',i,i,n,w,r)for i,(r,n,w) in v['ten'].items()],q)
                main.append(dict(label=v['label'],kind=k,ask=a,gross=b,platform=b*.9506-1.03*a,net=val(b,a),extra=val(b,a,200),
                    zero=threshold(round(b*1800000),0,target=0)/1000,one=threshold(round(b*1800000),0)/1000,
                    loss=sum(o['p']for o in p['out'] if val(o['q'][0]/1000,a,200)<0),peak=v['peak'],costs=sorted(e[0]for e in v['ten'].values())))
    return dict(panels=panel_rows,changes=fresh,results=scat,benchmarks=main,frozen=hist,chain=trace,certs=cert)
if __name__=='__main__':
    r=summary()
    (LAB.parent/'aggregate39.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
    print(r['changes'],r['frozen'][3],r['chain'][-2]['flow'],r['chain'][-1]['proof'])
