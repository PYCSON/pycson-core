"""Reduce reindexed tables to anonymous aggregates and recipe profiles."""
from track312 import *
from stress312 import G
from collections import Counter
import json
def pick(z):
    return {k:z[k]for k in ['ask','gross','cash','ub','risk','peak','mspend','mcount','label','down5','same']if k in z}
def signature(z):
    return dict(outcomes=z['outcomes'],allin=z['gross']*float(R)*.98-z['cash'])
def package(c):
    tab={g:get('screen312_'+c+'_'+g)for g in GROUPS}
    st=get('stress312'+c)
    a=tab[G]['B90-all'];d=st['details']['B90-all']
    day=get('depth312'+c)
    b=max(day['2'].values(),key=lambda z:z.get('cash',-999))
    second={**pick(b),'inputs':b['inputs'],'outcomes':b['outcomes'],'thirdBound':day['3']['B90-all']['ub']}
    x=d['outcomes']
    winner={**pick(a),'inputs':d['inputs'],'outcomes':x,'margin':d['margin'],'sameWax':pick(d['same'].get('W',{}))}
    profile={**signature(a),'outcomes':x}
    z={i:(n,w,p,q,r)for i,n,w,p,q,r in src312(c,G)if i in b['ids']}
    ten=[item('manual',str(i),str(i),n,w,p or q)for i,(n,w,p,q,r)in z.items()]
    o=calc(ten,public(get('pair312'+c)['top']))['out']
    bi={x['n']:x['w']for x in o}
    profile2={**signature(b),'outcomes':[[n,p,get('pair312'+c)['top'][n],bi[n]]for n,p,v in b['outcomes']]}
    u={g:[r['W0-zero']['ub'],r['M90-zero']['ub'],r['B90-zero']['ub'],max(r[k+'-zero'].get('cash',-999)for k in ('B90','M90','W0')),r['B90-all']['ub'],r['B90-lean']['ub']]for g,r in tab.items()}
    row=dict(tight=get('tight312'+c),meta=meta(c),bounds=u,best=winner,second=second,levels=st['shelf'],
             other={k:pick(v)for k,v in tab[G].items()if k.endswith('-all')},
             stress={k:pick(v)for k,v in st['variants'].items()},
             disjoint=[v['cash']for v in st['piles']])
    return row,profile,profile2
def clean(x):
    if isinstance(x,dict):return {k:clean(v)for k,v in x.items()}
    if isinstance(x,list)or isinstance(x,tuple):return [clean(v)for v in x]
    return round(x,9) if isinstance(x,float)else x
def savejson(p,d):p.write_text(json.dumps(clean(d),ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n',encoding='utf8')
def rollup(codes):
    by={};profiles={};history=get('earlier312')
    for c in codes:
        row,p,q=package(c);by[c]=row;profiles[c+' · 主样本']=p;profiles[c+' · 深度对照']=q
    savejson(ROOT/'profiles312.json',profiles)
    if codes!='ABC':return
    m=get('map312ABC');idx=m['indices'];seen=set();used=set()
    for c in codes:
        seq=get('screen312_'+c+'_'+G)['B90-all']['ids']
        s={idx[c][G][i]for i in seq};fal={idx[c][G][i]for i,x in zip(seq,by[c]['best']['inputs'])if ' | Falak ('in x[0]}
        assert len(s)==10 and 0 not in s
        by[c].update(new=len(s-seen),newFalak=len(fal-used),fcount=len(fal))
        seen|=s;used|=fal
        by[c]['pooled']={g:get('pool312_'+c+'_'+g)for g in ['Mil_ST','Mil_Normal']}
    zz={};ad={}
    for g in GROUPS:
        f=get('track312_'+g)
        zz[g]=dict(upper=f['union']['B90-zero']['ub'],all=f['union']['B90-all']['ub'],lean=f['union']['B90-lean']['ub'],
                   mix=pick(f['union']['B90-all']),fixed=f['fixed'])
        if g in ('Cla_Normal','Cla_ST','Res_ST'):ad[g]=get('adapt312_'+g)
    timed={k:(LAB.parent/'locks312'/('lock'+k+'.utc')).read_text().strip()for k in codes}
    for a,b in zip('AB','BC'):assert stamp(timed[a]).timestamp()<by[b]['meta']['second']
    res=dict(v='3.12',groups=GROUPS,locks=timed,earlier=history['end'],panels=by,
       total=sum(m['count'].values()),conflict=m['conflicts'],distinct=len(seen),falak=len(used),inventory=zz,adaptive=ad)
    savejson(LAB.parent/'aggregate312.json',res)
if __name__=='__main__':rollup(sys.argv[1]if len(sys.argv)>1 else CODES)
