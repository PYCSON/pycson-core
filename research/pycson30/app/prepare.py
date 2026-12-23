"""Generate lossless candidate windows for strictly positive 90%-reference recipes."""
from mix import *
from concurrent.futures import ProcessPoolExecutor
import sys
folder=ROOT/'regions'
WINS=['OP','QR','RU','UX']
tiers=['Mil_Normal','Con_Normal','Res_Normal','Ind_Normal','Mil_ST','Res_ST','Cla_ST','Cla_Normal']
def book(top,ban=False):
    return Book({n:dict(orders=[dict(price=p,remaining=1,filters=None)],unknown_quotes=[])for n,p in top.items() if not (ban and isT(n))},0)
def material(d):
 return {i:item('manual',i,i,n,w,p) for i,(p,n,w)in d.items()}
def create(k,tag,d,prices,times):
    a=material(d);q=book(prices,tag=='Mil_Normal')
    wins=[]
    solve(list(a.values()),q,guard=500,down=157293,positive=True,windows=wins)
    out=[];ids=set();need=set()
    for l,h,ub,candidates in wins:
        ids.update(x.asset for x,z in candidates)
        uses={x.asset:round(z*Y)for x,z in candidates}
        for x,z in candidates:
            for n,v in outputs(x.tier,x.col,x.st,l/10):need.add(n)
        out.append([str(l),str(h),ub,sorted(uses,key=int)])
    z=dict(k=k,tag=tag,total=len(a),cols=len(set(x.col for x in a.values())),times=times,d={i:d[i]for i in sorted(ids,key=int)},top={n:prices[n]for n in sorted(need)},windows=out)
    save(folder/(k+tag+'.gz'),z)
    print(k,tag,len(a),len(out),len(ids),max([len(x[-1])for x in out]or[0]),flush=True)
def run(args):
 path,k,tag=args
 if tag=='Mil_Normal' and (path/'data'/(k+'.gz')).exists():
    z=load(path/'data'/(k+'.gz'));return create(k,tag,z['d'],z['top'],z['times'])
 folder0=path/k
 if not folder0.exists():folder0=path/('29/PYCSON_2_9' if k in ('OP','QR') else '30')/k
 z=load(folder0/'quotes.gz');d={}
 for j,line in enumerate(open(folder0/(tag+'.tsv'),encoding='utf8'),1):
    i,p,n,w,*_=line.strip().split('\t');d[str(j)]=[int(p),n,w]
 return create(k,tag,d,z['top'],[m['ask']['start']for m in z['meta']])
