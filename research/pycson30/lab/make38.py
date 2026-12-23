from radar38 import *
from link37 import pair
groups=['Cla_Normal','Mil_Normal','Res_Normal']
def choose(g):
    ev=get('eval38_pulse_'+g)
    rd=get('radar_pulse_'+g+'_away')
    t=g[:3];q=public(get('pulse')['top'])
    src=material(rd['d']);paths=[]
    def add(z):
        ids=list(z['d']);names=[o['n'] for o in z['out']]
        if not paths or len(set(names)|{k for a,b in paths for k in b})<=36:paths.append((ids,names))
    for z in rd['menu']:
        if not z['slot']:continue
        p=report([src[i]for i in z['ids']+[z['slot']]],q)
        assert all(safe(src[i],'away')for i in p['d'])
        add(p);break
    if 'away' in ev and ev['away']['p']:add(ev['away']['p'])
    for z in rd['menu']:
        if not z['slot'] or len(paths)>75:continue
        p=report([src[i]for i in z['ids']+[z['slot']]],q)
        add(p)
    assert paths
    chosen=list(dict.fromkeys(i for k,xx in paths for i in k));book=sorted({n for k,xx in paths for n in xx})
    by=defaultdict(list);full={};cols=set()
    for x in fetch(g,'pulse'):
        if x.asset in chosen:cols.add(x.col)
        if safe(x,'away'):by[x.full].append(x)
    good=sorted(n for n,v in by.items() if v[0].col in cols)
    items={x.asset:x for n in good for x in by[n]}
    hot=list(dict.fromkeys(items[i].full for i in chosen))
    search=list(dict.fromkeys(hot+good))
    for n in search:
        v=by[n]
        cheap=sorted(v,key=lambda x:x.price);low=sorted(v,key=lambda x:x.w)
        by[n]=list(dict.fromkeys(i.asset for a,b in zip(cheap,low)for i in [a,b]))
    for p in range(1800):
        if len(chosen)>=1650:break
        for n in search:
            if len(by[n])>p and by[n][p]not in chosen:chosen.append(by[n][p])
            if len(chosen)>=1650:break
    print(g,len(chosen),len(cols),len(search),len(book),len(hot),flush=True)
    return dict(tier=t,st=False,search=search,hot=hot,books=book,target=paths[0][1],ref={'cash':paths[0][0]},use=set(chosen),d={})
def main():
    cfg={}
    for g in groups:
        for _ in range(480):
            if (LAB/('radar_pulse_'+g+'_away.gz')).is_file():break
            time.sleep(1)
        cfg[g]=choose(g)
    remap=defaultdict(dict)
    for rid,g,k,n,p,w,seed,idx in pair(LAB.parent/'work','L','M'):
        if g not in cfg or k not in cfg[g]['use']:continue
        cfg[g]['d'][str(rid)]=[p,n,w,int(seed),int(idx),None]
        remap[g][k]=str(rid)
    for g,c in cfg.items():
        assert len(c.pop('use'))==len(c['d'])
        c['ref']['cash']=[remap[g][i]for i in c['ref']['cash']]
    save(LAB.parent/'tool'/'seed38.gz',{'Alt'+g[:3]:c for g,c in cfg.items()})
if __name__=='__main__':main()
