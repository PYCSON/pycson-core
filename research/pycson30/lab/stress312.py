"""Run exclusion, shared shelf and financing sensitivities on every panel.
The second book here is optional historical evidence, not a contemporaneous bid."""
from basket312 import *
FAL='M4A4 | Falak'
ARAB='The Arabesque Collection'
G='Cla_Normal'
def stress(code):
    top=get('pair312'+code)['top']
    desk={i:(n,w,p,q,r) for i,n,w,p,q,r in src312(code,G)}
    f={i for i,(n,*_)in desk.items() if n.startswith(FAL+' (')}
    arab={i for i,(n,*_)in desk.items() if I[unpack(n)[0]][1]==ARAB}
    assert f and arab>=f
    path=WORK/(code+'sensitivity312.txt')
    base=WORK/(code+'312_'+G+'.txt')
    if not base.is_file():
        with base.open('w')as out:write312(out,G,top,src312(code,G))
    with base.open()as h:
        header=next(h);stations={}
        for l in h:
            if l.startswith('-1'):break
            i,v=l.split(' ',1);stations[int(i)]=v.split(' ',2)[:2]
        tail=h.read()
    def test(banned=(),drop=lambda q:False,bp=0):
        book={}
        with path.open('w')as h:
            h.write(header)
            for i,(n,w,p,q,r)in desk.items():
                if i in banned:continue
                if i in f and drop(q):q=0
                q=(q*(10000+bp)+9999)//10000
                if not (p or q):continue
                book[i]=n,w,p,q,r
                j,weight=stations[i]
                h.write(f'{i} {j} {weight} {p} {q} {r}\n')
            h.write('-1\n'+tail)
        return evaluate312(native(path,['B90']),book,public(top))['B90-all']
    variants=dict(noFalak=test(f),noArab=test(arab),level=test(drop=lambda q:q==14995),
        shelf=test(drop=lambda q:q<=15000),plus3=test(bp=300),plus6=test(bp=600))
    # Reoptimize after removing the winning inputs. This does NOT replenish buyers.
    piles=[];ban=set()
    for _ in range(18):
        v=test(ban)
        if v.get('cash',-1)<=0:break
        assert not ban.intersection(v['ids'])
        ban.update(v['ids']);piles.append(v)
    variants['stop']=v
    orig=get('screen312_'+code+'_'+G)
    assert piles and piles[0]==orig['B90-all']
    detail={}
    for mode,s in list(orig.items())+list(variants.items()):
        if 'ids'not in s or not(mode.endswith('all') or mode in ('level','shelf','noFalak','noArab')):continue
        inputs=[];ten=[]
        for i,venue in zip(s['ids'],s['src']):
            n,w,p,q,r=desk[i];ten.append(item('manual',str(i),str(i),n,w,p if venue=='W' else q))
            inputs.append([n,p,q,r,venue])
        calc0=calc(ten,public(top));same={}
        for venue,j in [('W',1),('M',2)]:
            if all(x[j] and (venue=='W' or x[3]>=90) for x in inputs):
                t=[item('manual',v.asset,v.asset,v.full,v.raw,u[j])for u,v in zip(inputs,ten)]
                same[venue]=actual(t,[venue]*10,public(top),'all')
        detail[mode]=dict(inputs=inputs,same=same,margin=calc0['margin'],wear=calc0['m'],
                          outcomes=[[o['n'],o['p'],o['q'][0],o['w']]for o in calc0['out']])
    counts=Counter(desk[i][3]for i in f if 0<desk[i][3]<=15000 and desk[i][4]>=90)
    data=dict(variants=variants,piles=piles,details=detail,shelf=dict(counts))
    dump('stress312'+code,data)
    print(code,counts,[(k,round(x.get('cash',-99),4),round(x.get('ub')or -99,4))for k,x in variants.items()],len(piles),flush=True)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3)as pool:list(pool.map(stress,sys.argv[1:]))
