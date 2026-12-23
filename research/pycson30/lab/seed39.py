"""Rebuild local-only seed from two matching public captures. Never publish live IDs."""
from link37 import *
from deck39 import *
from itertools import zip_longest
def build(folder):
    modes={'Cla_ST':'MixST','Cla_Normal':'MixCla','Mil_Normal':'MixMil','Res_Normal':'MixRes'}
    kits={};wanted={};pools={};q=public(get('market39')['top'])
    for g,m in modes.items():
        tier,st=g.split('_');st=st=='ST'
        cfg=dict(tier=tier,st=st,search=[],hot=[],books=[],target=10,ref={},d={})
        kits[m]=cfg;books=cfg['books'];hot=cfg['hot'];ids=[];cols=set()
        v=get('sweep39_market39_'+g)
        for kind in ['cash','cut10','cut15','mix','unit','plain']:
            ten=v[kind].get('ten',{})
            if not ten:continue
            t=[item('manual',i,i,n,w,p)for i,(p,n,w)in ten.items()]
            names=list(dict.fromkeys(books+[r['n'] for r in report(t,q)['out']]))
            if len(names)>28:continue
            books[:]=names
            ids+=list(ten);cols.update(x.col for x in t)
            hot[:]=list(dict.fromkeys(hot+[x.full for x in t]))
        assert ids and all(c!=ARAB and not any(isT(n)for n,l,h in O[tier,c])for c in cols)
        cfg['ref']['cash']=ids[:10]
        # Add complete output baskets for further wear bands, never part of a basket.
        for u in (45,37,50,28,60,18,8,1,73,90):
            for c in sorted(cols):
                names=list(dict.fromkeys(books+[n for n,v in outputs(tier,c,st,F(u,100))]))
                if len(names)<=28:books[:]=names
        by=defaultdict(list)
        with gzip.open(LAB/('market39_'+g+'.tsv.gz'),'rt',encoding='utf8') as f:
            for ln in f:
                i,n,p,w=ln.strip().split('\t')
                if I[unpack(n)[0]][1] in cols:by[n].append((int(p),i))
        best=sorted(by,key=lambda n:(min(by[n])[0],n))
        series=defaultdict(list)
        for n in best:series[I[unpack(n)[0]][1]].append(n)
        search=list(dict.fromkeys(hot+[n for r in zip_longest(*series.values())for n in r if n]))[:96]
        cfg['search']=search
        ids=list(dict.fromkeys(ids+[i for r in zip_longest(*(sorted(by[n])[:60]for n in search))for pair0 in r if pair0 for p,i in [pair0]]))[:1250]
        wanted[g]=set(ids);pools[g]={}
        print(m,len(books),len(search),len(ids),len(cols))
    for rid,g,i,n,p,w,seed,paint in pair(folder,'A','B'):
        if g in wanted and i in wanted[g]:
            pools[g][i]=str(rid)
            kits[modes[g]]['d'][str(rid)]=[p,n,w,int(seed),int(paint),None]
    compact={}
    for g,m in modes.items():
        k=kits[m];d=k['d']
        assert len(d)==len(wanted[g])
        ref=k['ref']['cash']=[pools[g][i]for i in k['ref']['cash']]
        compact[m]={**k,'d':{str(j):d[i] for j,i in enumerate(ref,1)},'ref':{'cash':list(map(str,range(1,11)))}}
    save(ROOT/'seed39.gz',kits)
    (ROOT/'seed39.json').write_text(json.dumps(compact,ensure_ascii=False),encoding='utf8')
if __name__=='__main__':build(WORK)
