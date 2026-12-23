"""Publish only aggregate bounds, anonymized counts and selected solutions."""
from routes311 import *
from follow311 import simple
import json
def build(s):
    live=s!='union311';d=get(s);m=get(MAP[s])if s in MAP else None
    meta=dict(panel=s)
    if live:
        meta.update(times=[x['t']for x in d['info'].values()],rows=sum(d['live'].values()))
    else:meta.update({k:sum(x[k]for x in d['summary'].values())for k in ['count','returns','three']})
    if m:meta.update({k:sum(len(x[k])for x in m.values()) for k in ['new','cuts']})
    routes={g:get('route311_'+s+'_'+g)for g in GROUPS}
    rents={g:get('rent311_'+s+'_'+g)['ub']for g,t in routes.items()if t['pool0']['ub']>0}
    keys=['std'+str(i)for i in range(7)]+['d500']
    if m:keys+=['chg'+str(j)for j in range(1,5)]
    bounds={k:max(t[k]['ub'] for t in routes.values() if t[k]['ub']is not None)for k in keys}
    best={}
    for k in ['std0','std2','std6']:
        ev,g,t=max((t[k]['ev'],g,t[k])for g,t in routes.items() if 'ev'in t[k])
        assert ev<=bounds[k]+1e-7
        best[k]=dict(simple(t),group=g)
    flags={};discounts={};lean=[];examples={}
    if live:
        front=get('front311_'+s)
        for g,b in front.items():
            for key,y in b.items():
                assert y['flag']!='open',(s,g,key)
                if y['flag']=='yes':
                    flags.setdefault(key,[]).append(g)
                    t=y['top']
                    if key not in examples or t['line']>examples[key]['ev']:
                        examples[key]=dict(group=g,label=t['label'],ev=t['line'],core=t['core'])
            wins=[int(k[1:])for k,v in b.items() if k.startswith('d')and v['flag']=='yes']
            if wins:
                level=min(wins)
                assert level==550 or b['d'+str(level-50)]['flag']=='no',(s,g,level)
                discounts[g]=level
            for i in range(7):
                k='low'+str(i)
                assert routes[g][k]['ub']<=0 or k in b
                if k in b and b[k]['flag']=='yes':lean.append(i)
    return dict(meta=meta,bounds=bounds,flags=flags,lean=min(lean,default=None),discounts=discounts,
        examples=examples,best=best,pooled=sum(rents.values())-float(FIX),rent=rents)
def main():
    panels=[build(s)for s in HISTORY+LIVE311+['union311']]
    target=get('route311_start311_Cla_ST')['d1000']
    data=dict(version='3.11',tests=dict(panels=len(panels)-1,groups=len(GROUPS),links=len(MAP),rows=sum(x['meta'].get('rows',0)for x in panels)),
        panels=panels,goal=get('goal311'),shock=get('shock311'),follow=get('follow311'),target=dict(simple(target),gross=target['gross'],outcomes=target['outcomes']),
        cost=dict(A=float(A),R=float(R)*.98,FIX=float(FIX)))
    assert len(data['follow'])==27 and len(panels)==15
    (LAB.parent/'aggregate311.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=1)+'\n',encoding='utf8')
    print(data['tests'])
    for p in panels:print(p['meta']['panel'],p['lean'],p['discounts'],[k for k in p['flags']if k.startswith('change')],round(p['pooled'],5))
    for k in ['std0','std2','std6']:
        print(k,max(x['bounds'][k]for x in panels[:-1]),max((x['best'][k]for x in panels[:-1]),key=lambda x:x['ev']))
if __name__=='__main__':main()
