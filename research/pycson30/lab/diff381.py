from link37 import *
from public38 import *
from reverse38 import *
def join(cur,ab):
    folder=LAB.parent/'work'
    m=pair(folder,'T','U');n=pair(folder,*ab);prev=next(m,None)
    out={k:dict(to=[0],new=[],cuts=[],up=0,ok=0)for k in GROUPS}
    for rec in n:
        i,g,j,name,ask,w,*_=rec
        d=out[g]
        while prev and prev[0]<i:
            p=out[prev[1]];assert len(p['to'])==int(prev[2]);p['to'].append(0);prev=next(m,None)
        if prev and prev[0]==i and prev[3]==name and prev[5:]==rec[5:]:
            assert prev[1]==g and int(prev[2])==len(d['to'])
            d['to'].append(int(j))
            if ask<prev[4]:d['cuts'].append(int(j))
            if ask>prev[4]:d['up']+=1
            d['ok']+=1;prev=next(m,None)
        else:d['new'].append(int(j))
    for k,d in out.items():
        d['to'].extend([0]*(get('noon')['live'][k]+1-len(d['to'])))
        assert d['ok']+len(d['new'])==get(cur)['live'][k]
    print(cur,sum(len(d['new']) for d in out.values()),sum(len(d['cuts']) for d in out.values()),sum(d['ok']for d in out.values()),flush=True)
    dump('map381_'+cur,out)
def reprice(cur,d,g,kind):
    base=get('radar_noon_'+g+'_'+kind);mp=d['to'];q=public(get(cur)['top'])
    trg={str(mp[int(i)])for i in base['d']if mp[int(i)]}
    fresh={str(i)for i in d['new']+d['cuts']};new={str(i)for i in d['new']}
    rows={};by=defaultdict(list)
    with gzip.open(LAB/(cur+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
        for line in f:
            i,n,p,w=line.strip().split('\t')
            if i not in fresh and i not in trg:continue
            x=item('manual',i,i,n,w,int(p))
            if not safe(x,kind):continue
            rows[i]=x
            if i in fresh:by[x.col].append(x)
    maps={c:Range(xx) for c,xx in by.items()}
    uniq=set();basehit=set();hits=set();passed=set();afford=set();seen=set();intact=known=0
    best=None
    for row in base['menu']:
        c=row['c'];lo,hi=F(row['lo']),F(row['hi']);ids=[str(mp[int(i)])for i in row['ids']]
        alive=all(i in rows for i in ids);intact+=int(alive)
        if c not in maps:continue
        x=maps[c].query(lo,hi,ids)
        if not x:continue
        # Check every qualifying new entry for alarm counts. Re-evaluate
        # only the cheapest per window since the payoff is constant within.
        u=maps[c];l=bisect_right(u.w,lo);r=bisect_left(u.w,hi)
        for y in u.xs[l:r]:
            if y.asset in ids:continue
            uniq.add(y.asset)
            if y.price<=row['base']:basehit.add(y.asset)
            if y.price<=row['cap']:
                hits.add(y.asset)
                if alive:afford.add(y.asset)
        if not alive:continue
        ten=[rows[i]for i in ids]+[x];seen.add(x.asset)
        m=sum(o.w for o in ten)/10
        if any(q.quote(n,v) is None or any(abs(v-u)<=F(1,20)for u in CUT) for c0 in {o.col for o in ten}for n,v in outputs(x.tier,c0,x.st,m)):continue
        y=report(ten,q);known+=1
        if y['extra']>=1 and x.price<=row['cap'] and min(o['q'][0]for o in y['out'])*.98*.97*.98>=12000:passed.add(tuple(sorted(ids+[x.asset])))
        if best is None or y['extra']>best['extra']:best=dict(y,slot=x.asset,new=x.asset in new,cap=row['cap'])
    return dict(alarms=len(base['menu']),retained=intact,candidates=len(uniq),cheap=len(basehit),thick=len(hits),
        survived=len(afford),fully_priced=known,triggered=len(passed),best=best)
def run(cur):
    m=get('map381_'+cur)
    for g in GROUPS:
        for k in (['one','line','away']if g=='Cla_Normal'else ['one']):
            stem='radar_noon_'+g+'_'+k
            for _ in range(240):
                if (LAB/(stem+'.gz')).exists():break
                time.sleep(1)
            v=reprice(cur,m[g],g,k);dump('match381_'+cur+'_'+g+'_'+k,v)
            print(cur,g,k,*[v[z]for z in ('alarms','retained','candidates','cheap','thick','triggered')],v['best'] and round(v['best']['extra'],4),flush=True)
if __name__=='__main__':
    n,ab=sys.argv[1:]
    if ab!='-':join(n,ab)
    run(n)
