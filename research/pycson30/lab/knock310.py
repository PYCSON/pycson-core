"""Within each panel, remove one or ten exact listings, then solve afresh."""
from experiment310 import *
def knockout(s):
    g='Cla_ST';prefix=s+'_'+g;d=get('result310_'+prefix)['lean']
    if not d.get('ids'):raise ValueError('no lean candidate')
    txt=(WORK/(s+'-'+g+'.txt')).read_text();raw,tail=txt.split('\n-1\n',1)
    head,*rows=raw.splitlines()
    inp={i:f'{i} {c} {p} {w} 0\n'for i,c,p,w,f in map(str.split,rows)}
    asks={};tags=Counter();q=public(get(s)['top'])
    with gzip.open(LAB/(prefix+'.tsv.gz'),'rt',encoding='utf8')as f:
        for ln in f:
            i,n,p,w=ln.strip().split('\t')
            asks[i]=(int(p),n,w);tags[n,w]+=1
    sig=[asks[i][1:] for i in d['ids']]
    def run(ban):
        text0=head+'\n'+''.join(row for i,row in inp.items() if i not in ban)+'-1\n'+tail
        txt=subprocess.check_output([str(WORK/'basket310')],input=text0,text=True)
        k,u,b,_,*ids=next(ln.split()for ln in txt.splitlines()if ln.startswith('lean '))
        r=dict(upper=int(u)*1e-9)
        if ids:
            a=[item('manual',i,i,asks[i][1],asks[i][2],asks[i][0])for i in ids];pv=report(a,q)
            assert not set(ids)&ban and len(set(ids))==10 and max(Counter(x.col for x in a).values())<=6
            cost,rate,_=model(k);ev=pv['gross']*rate-pv['ask']*cost
            assert int(b)<=int(u) and -1e-8<=int(b)*1e-9-ev<=5e-8
            r.update(ev=ev,ids=ids,label=pv['label'])
        return r
    singles=[run({i})for i in d['ids']]
    after=run(set(d['ids']))
    z=dict(single=singles,after=after,signatures=sig,unique=[tags[v]==1 for v in sig])
    dump('drop310_'+s,z)
    print(s,round(d['ev'],4),sum(r['upper']<=0 for r in singles),sum(r.get('ev',0)>0 for r in singles),round(after['upper'],4),sum(z['unique']),flush=True)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3)as pool:list(pool.map(knockout,sys.argv[1:]))
