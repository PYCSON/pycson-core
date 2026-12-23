"""Forward-only tests on the no-Prisma 2 anchors locked before each next panel."""
from routes311 import *
from reverse38 import threshold
from datetime import timedelta
def budget(p):
    return threshold(round(p['gross']*1800000),0,target=1000)/1000
def simple(p):
    if not p:return None
    return dict(ask=p['ask'],ev=p['card'],goal=budget(p),label=p['label'],core=p['core'],peak=p['peak'])
def test_link(first,second,link,g,k):
    m=get('map310_'+link)[g];a=get('route311_'+first+'_'+g)[k]
    refs={str(m['to'][int(i)])for i in a['ids']if m['to'][int(i)]}
    new=set(map(str,m['new']));cuts=set(map(str,m['cuts']));delta=(cuts|new)-refs
    q=public(get(second)['top']);d=dict(first=first,second=second,group=g,anchor=k,kept=len(refs),firstPlan=simple(a),slots={},
        same=None,changed=len(delta),firstSeen=len(new),cuts=len(cuts),reopt=simple(get('route311_'+second+'_'+g)['std0']))
    if len(refs)==10:
        b=price311(list(obtain(second,g,refs).values()),q)
        d['same']=simple(b)
    if len(refs)<6 or not delta:return d
    with prepare311(second,g).open()as f:
        head=next(f);rows=[]
        for row in f:
            if row.startswith('-1'):break
            i,c,p,w,_=row.split()
            if i in refs or i in delta:rows.append(f'{i} {c} {p} {w} {int(i in delta)}\n')
        if len(rows)<10:return d
        raw=subprocess.check_output([str(WORK/'caps311'),str(index311(g))],input=head+''.join(rows)+'-1\n'+f.read(),text=True)
    for name,u,b,steps,*ids in map(str.split,raw.splitlines()):
        if not name.startswith('chg'):continue
        n=int(name[-1]);u=int(u)
        if u< -3*10**18:continue
        r=d['slots'][n]=dict(upper=u/1e9-float(FIX),plan=None)
        if not ids:continue
        assert len(set(ids)&refs)==10-n and len(set(ids)&delta)==n
        ten=obtain(second,g,set(ids));p=price311(list(ten.values()),q)
        assert p and p['core']==0 and -1e-8<=int(b)/1e9-p['beforeFixed']<5e-8 and int(b)<=u
        fixed=sum(x.price for i,x in ten.items()if i in refs)/1000
        oldcols=Counter(x.col for i,x in obtain(first,g,set(a['ids'])).items()if str(m['to'][int(i)])not in ids)
        newcols=Counter(x.col for i,x in ten.items()if i in delta)
        r.update(plan=simple(p),changedAsk=round(p['ask']-fixed,3),cap=round(budget(p)-fixed,3),newSeries=oldcols!=newcols,
                 fresh=len(set(ids)&new),cuts=len(set(ids)&cuts))
    return d
def run():
    v=[]
    for left,right,mp in [('start311','later311','later311'),('later311','end311','end311'),('start311','end311','direct311')]:
        for g in GROUPS:
            v.append(test_link(left,right,mp,g,'std0'))
        v.append(test_link(left,right,mp,'Cla_ST','d1000'))
        print(left,right,v[-1]['same'],[(k,round(x['upper'],3))for k,x in v[-1]['slots'].items()],flush=True)
    dump('follow311',v)
if __name__=='__main__':run()
