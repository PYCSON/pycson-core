from link37 import *
from public38 import *
def join(cur,ab,old,other):
    folder=LAB.parent/'work'
    m=pair(folder,*other);n=pair(folder,*ab);prev=next(m,None)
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
        d['to'].extend([0]*(get(old)['live'][k]+1-len(d['to'])))
        assert d['ok']+len(d['new'])==get(cur)['live'][k]
    print(cur,sum(len(d['new']) for d in out.values()),sum(len(d['cuts']) for d in out.values()),sum(d['ok']for d in out.values()),flush=True)
    dump('map310_'+cur,out)
if __name__=='__main__':join(*sys.argv[1:])
