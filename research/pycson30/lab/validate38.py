from batch38 import *
def book(s):
    r=rules(s);q=public(get(s)['top']);st=[];anchors={}
    for g,z in plans(s).items():
        y=get('stress_'+s+'_'+g)[0]
        assert y['status'] in ('OPTIMAL_PRICED','NO_POSITIVE_PRICED')
        ids=set(z['ids'])|set(y.get('ids',[]))
        with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
            a={}
            for line in f:
                i,n,p,w=line.rstrip().split('\t')
                if i in ids:a[i]=item('manual',i,i,n,w,int(p))
        assert set(a)==ids and all(independent(x)for x in a.values())
        def exact(p):
            ten=[a[i]for i in p['ids']]
            u=calc(ten,q)
            gross=sum(o['q'][0]*o['p']/1000 for o in u['out'])
            ask=sum(x.price for x in ten)*.001
            assert abs(gross-p['gross'])<1e-7 and abs(ask-p['ask'])<1e-7
            assert all(not isT(o['n']) for o in u['out'])
            return dict(ids=u['ids'],label=u['label'],out=u['out'],ask=ask,gross=gross)
        base=exact(z)
        anchors[g]=[[x.full,float(x.raw)]for x in (a[i]for i in z['ids'])]
        if y['lb']>0:st.append(exact(y))
    m=full(st,fx=.01,apr=.05)
    assert abs(m['expected']-r['refit'][0]['lower'])<1e-6
    print(s,'refitted',len(st),*[round(m[k],5)for k in ('debit','expected','win','median','buffer','peak','worst10','exit')],flush=True)
    if s=='replay_market':
        seed=load(ROOT/'seed37.gz')
        for g,x in anchors.items():
            d=seed[g]
            assert sorted(x)==sorted([d['d'][i][1],float(d['d'][i][2])]for i in d['ref']['cash'])
    return dict(st=st,stats=m,anchors=anchors)
if __name__=='__main__':dump('refitdata',{s:book(s)for s in STEMS})
