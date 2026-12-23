from deck39 import *
from time import monotonic
def measure(pair):
    s,g=pair
    started=monotonic();stem=WORK/(s+'-'+g+'.txt')
    banned=[str(i)for i,c in enumerate(groups(g.split('_')[0]))if c in BLOCK]
    if not banned:banned=['159']
    with stem.open()as src:
        proc=subprocess.run([str(WORK/'sweep39'),*banned],stdin=src,capture_output=True,text=True,check=True)
    r={};m=set();top=get(s)['top'];prices=public(top)
    rows=0
    for line in proc.stdout.splitlines():
        tag,ub,best0,calls,*ids=line.split()
        r[tag]=[int(ub),int(best0),int(calls),ids];m.update(ids)
    a={};nums=changed(s,g)
    with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
        for row in f:
            i,n,p,w=row.rstrip().split('\t')
            if i in m:a[i]=item('manual',i,i,n,w,int(p))
            if i in m:assert safe(a[i],'away')
    out={}
    for tag,(u,b,calls,ids) in r.items():
        cut=int(re.search(r'[0-9]+',tag)[0])/100 if tag.startswith(('cut','fresh','other')) else 0
        shock=0 if tag in ('plain','mix')else 200
        z=dict(upper=None if u< -3*10**18 else u/1e9-float(FIX),calls=calls)
        if ids:
            t=[a[i]for i in ids];p=report(t,prices);discounted=sum(x.price for x in t if not tag.startswith('fresh') or int(x.asset)in nums)/1000
            cost=p['ask']-cut*discounted
            if tag.startswith('other'):assert all(x.col not in BLOCK for x in t)
            if tag.startswith('fresh'):assert discounted>0
            margin=p['gross']*float(R)*(1-shock/10000)-cost*float(A)
            assert -1e-8<=b/1e9-margin<=4e-8,(s,g,tag,b,margin)
            assert b<=u and len(set(ids))==10 and max(Counter(x.col for x in t).values())<=(10 if tag in ('plain','threeNew')else 6)
            cnt=len({int(i)for i in ids}&nums)
            assert cnt>=dict(oneNew=1,threeNew=3).get(tag,0)
            low=min(x['q'][0] for x in p['out'])*.0009506*(1-shock/10000)
            assert low>=12-1e-8 or tag in ('plain','mix','unit')
            v=val(p['gross'],cost,shock)
            assert v<=z['upper']+1e-6
            z.update(net=v,discounted=discounted,margin=margin,ask=p['ask'],gross=p['gross'],floor=low,changed=cnt,label=p['label'],ten=p['d'],
                     peak=p['peak'],loss=sum(x['p']for x in p['out']if val(x['q'][0]/1000,cost,shock)<0))
        out[tag]=z
    print(s,g,round(monotonic()-started,2),{k:round(z['upper'],3) if z['upper'] is not None else None for k,z in out.items()},flush=True)
    dump('checkbound39_'+s+'_'+g,out)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3) as pool:list(pool.map(measure,[(s,g) for s in sys.argv[1:]for g in GROUPS]))
