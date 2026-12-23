from experiment310 import *
from datetime import timedelta
from itertools import product
import json,sys

def pick(s):
    return get('pair310_'+s+'_Cla_ST')
def inspect(s,tenlists):
    wanted=set(chain.from_iterable(tenlists));a={}
    with gzip.open(LAB/(s+'_Cla_ST.tsv.gz'),'rt',encoding='utf8')as f:
        for row in f:
            i,n,p,w=row.strip().split('\t')
            if i in wanted:
                a[i]=item('manual',i,i,n,w,int(p))
                assert safe(a[i],'away')
    q=public(get(s)['top']);plans=[]
    for ids in tenlists:
        assert len(ids)==len(set(ids))==10 and len(set(ids)&a.keys())==10
        t=[a[i]for i in ids]
        assert max(Counter(x.col for x in t).values())<=6 and evaluate(t,q)
        v=report(t,q)
        assert min(o['q'][0]for o in v['out'])*9506*98>=12000*10000*100
        plans.append(v)
    return plans

def joint(plans):
    assert len(set(chain.from_iterable(p['d']for p in plans)))==20
    fees={}
    a=sum(p['ask']for p in plans);g=sum(p['gross']for p in plans)
    for k in ['card','lean','friction','bank']:
        cost,rate,fix=model(k)
        fees[k]=g*rate-a*cost-fix
    p=q=0;offers=Counter();loss={0:0,5:0,10:0}
    for x,y in product(*(v['out']for v in plans)):
        w=x['p']*y['p'];same=x['n']==y['n']
        if same:
            assert x['q'][0]==y['q'][0]
            p+=w;q+=w*x['q'][0]/1000;offers[x['n']]+=w
        for pct in loss:
            inc=(x['q'][0]+y['q'][0]*(1-same*pct/100))/1000*model('lean')[1]-a*model('lean')[0]
            loss[pct]+=w*(inc<0)
    exposed=q*model('lean')[1]
    return dict(ask=a,gross=g,ev=fees,same=p,exposed=exposed,loss=loss,breakPct=100*fees['lean']/exposed if exposed else None,
                fallback5=fees['lean']-.05*exposed,fallback10=fees['lean']-.1*exposed,common=dict(offers))

def follow(base,ends):
    ten=[v['ids']for v in pick(base)['2']['best']['recipes']]
    initial=[r.copy()for r in ten]
    for s in ends:
        mp=get(MAP[s])['Cla_ST']['to']
        ten=[[str(mp[int(i)])if int(i)else '0'for i in ids]for ids in ten]
    n=sum(i!='0'for ids in ten for i in ids)
    d=dict(start=base,end=s,retained=n)
    if n==20:
        v=inspect(s,ten);old=inspect(base,initial)
        assert [[(n,w)for _,n,w in p['d'].values()]for p in v]==[[(n,w)for _,n,w in p['d'].values()]for p in old]
        c,r,_=model('lean')
        d['net']=[p['gross']*r-p['ask']*c for p in v]
        d['joint']=joint(v)['ev']['lean']
    return d

def stampinfo(s):
    d=get(s);obs=list(d['info'].values())
    hh=lambda t:(stamp(t)+timedelta(hours=8)).strftime('%H:%M:%S')
    return dict(s=s,inventory=sum(d['live'].values()),times=[hh(z['t'])for z in obs],quotes=[hh(z['bid'])for z in obs],
         delta=max(abs((stamp(z['t'])-stamp(z['bid'])).total_seconds())for z in obs))
def result(names):
    panels=[];compare=[];tests=defaultdict(list);combined=set();common=None
    for s in names:
        meta=stampinfo(s);d=pick(s);p=d['2']['best']['recipes']
        plans=inspect(s,[x['ids']for x in p]);byid=joint(plans)
        assert abs(sum(x['ev']for x in p)-byid['ev']['lean'])<1e-7
        assert all(quot>0 for quot in [x['ev']for x in p])
        sig={(n,w)for v in p for n,w,r in v['sig'] if r==1}
        combined.update(sig);common=sig if common is None else common&sig
        summary=dict(meta=meta,single=d['1']['best']['margin'],pair=byid,proof=d['2']['states'],
            portfolio=[{k:v[k]for k in ('ev','ask','label','loss','limitPct','peak','single')}for v in p],
            slots=len(sig),remaining=get('drop310_'+s)['after']['upper'],
            simple=get('result310_'+s+'_Cla_ST')['lean']['ev'],bound={},observed={})
        rows={g:get('result310_'+s+'_'+g)for g in GROUPS}
        for g,vals in rows.items():
            for k,v in vals.items():tests[k].append(v)
        for k in rows['Cla_ST']:
            summary['bound'][k]=max((v[k]['upper']for v in rows.values()if k in v and v[k]['upper'] is not None),default=None)
            summary['observed'][k]=max((v[k]['ev']for v in rows.values()if k in v and 'ev'in v[k]),default=None)
        panels.append(summary)
        if s not in PRE:continue
        m=get(MAP[s]);prev=PRE[s];z=get('result310_'+s+'_Cla_ST_fixed')
        point=follow(prev,[s])
        point.update(fresh=sum(len(x['new'])for x in m.values()),cuts=sum(len(x['cuts'])for x in m.values()),
            selected=len(changed(s,'Cla_ST')),fixed={},dynamic={})
        for k in [f'{p}{i}'for i in range(1,5)for p in ['new','cheap']]:
            take=lambda obj:{key:obj.get(k,{}).get(key)for key in ['ev','upper','changedAsk','cap1','label']}
            point['fixed'][k]=take(z);point['dynamic'][k]=take(rows['Cla_ST'])
        compare.append(point)
    out={}
    for k,a in tests.items():
        out[k]=dict(cases=len(a),best=max(x['ev']for x in a if 'ev'in x),bound=max(x['upper']for x in a if x['upper']is not None),
            positive=sum(x.get('ev',0)>0 for x in a),unresolved=sum((x['upper']or -999)>0>=x.get('ev',0) for x in a))
    refined=get('refined310')
    for case in refined:
        for k,r in case['extra'].items():
            ids=r.pop('ids')
            if case['s']not in names:continue
            if r['result']=='positive':
                assert k=='cheap2' and case['g']=='Cla_ST' and len(set(ids)&changed(case['s'],case['g']))==2
                v=inspect(case['s'],[list(map(str,ids))])[0]
                cost,remit,_=model(k)
                assert abs(v['gross']*remit-cost*v['ask']-r['ev'])<1e-7
                r.update(ask=v['ask'],label=v['label'],card=val(v['gross'],v['ask'],200))
            stats=out[k]
            stats.setdefault('probePositive',stats['positive'])
            if r['result']!='open':stats['unresolved']-=1
            if r['result']=='positive':stats['positive']+=1
    return dict(capacity=get("capacity310"),refined=refined,panels=panels,changes=compare,tests=out,signatures=len(combined),intersection=len(common),
         last=follow('base310',['next310','last310']) if 'last310'in names else None)
if __name__=='__main__':
    names=SLICES+NEW[:(int(sys.argv[1])if len(sys.argv)>1 else 3)]
    j=result(names)
    (LAB.parent/'aggregate310.json').write_text(json.dumps(j,ensure_ascii=False,indent=1),encoding='utf8')
    print('material signatures',j['signatures'],j['intersection'],'last',j['last'])
    for v in j['panels']:
        print(v['meta']['s'],*[round(x,4)for x in (v['single'],v['pair']['ev']['lean'],v['pair']['same'],v['pair']['fallback5'],v['pair']['breakPct'])])
