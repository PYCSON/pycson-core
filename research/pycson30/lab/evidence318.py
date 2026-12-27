import reverse317 as r
import json,sys
from pathlib import Path
def read(p):
    return Path(p).read_text(encoding='utf-8-sig')
def load(args):
    root,depth,first,second,*rest=args
    return [root,json.loads(read(depth)),*(list(map(json.loads,read(p).splitlines()))for p in (first,second)),*(json.loads(read(p)) for p in rest)]
core,e,f=r.core,r.e,r.f
def market(data):
    schema,groups,out=core.catalog(data[0],core.FIVE+f.ORDER)
    base,book,past=core.archived(data[:17])
    asks,dom,ps,raw,extra,more,low,deep,secondary=data[17:]
    known=base+e.old.v.intake(asks+[[n,w,p/e.FX,s] for n,w,p,s in dom+extra['asks']],
                             groups,schema,{'ECO','Land','LIS'})
    fresh,err=r.parse(more,groups,schema)
    additional,err2=r.parse(low,groups,schema)
    allrows=known+additional+fresh
    newbooks={**deep,**secondary}
    frames=core.tiles(out,{**raw,**newbooks},True,fixed=book)
    daily=past+f.parse_sales(ps,groups,schema,27)
    return schema,groups,out,allrows,frames,daily
from collections import Counter

def calculate(known,west,east,undated):
    s,g,o,rows,frames,daily=known
    added=e.old.v.intake(west+[[n,w,p/e.FX,t]for n,w,p,t in east],g,s,{'Land','Baltic','Bandit','ECO'})
    prints=e.old.v.intake(undated,g,s,{'skinport','float','youpin'})
    extra,counts=r.unique(added,rows)
    pool,merged=r.unique(rows+added,[])
    print(counts,merged,flush=True)
    result=dict(original=len(rows),added=counts,merged=merged,scenarios={},tiles=len(frames),undated=len(prints))
    # Never give a time or a fill to the undated observations. Index the
    # second block solely for pack's substitution budget.
    def solve(label,base,marks,k,q=False,rate=1.):
        if len(base+marks)<10:
            result['scenarios'][label]=None
            return
        model=f.Replay(base+marks,[])
        model.n=len(base)
        model.mark=[x.face_usd for x in marks]
        model.reprice(rate)
        z,v=core.best(model,frames,k=k,**(dict(rank=3,only_q3=True) if q else {}))
        if z is None:
            result['scenarios'][label]=None
            return
        chosen=[x for x in v if x in marks]
        regular=[x for x in v if x not in marks]
        if len(chosen)>k or len(regular)+len(chosen)!=10 or list(e.old.s.conflicts(v)):
            raise ArithmeticError('substitution')
        reg=sum(x.face_usd for x in regular)
        special=sum(x.face_usd for x in chosen)
        if abs(z['cost']-(reg*rate+special)*f.r.RATE)>1e-6:
            raise ArithmeticError('cost')
        head=min(z['net'][0]-1,z['net'][1]-core.c.EPS,z['net'][2])/f.r.RATE
        record=dict(mix=z['mix'],net=z['net'],cost=z['cost'],loss4=z['loss4'],ordinary=reg,
                    fraction=rate,sub_cost=special,sub_count=len(chosen),cap=k,
                    substitutes=dict(Counter(x.title for x in chosen)),sources=z['sites'],
                    limit_sub_total=special+head,inputs=z['inputs'],margin=z['margin'],
                    criterion='third' if q else 'joint',mean=z['mean'],band=z['band'])
        result['scenarios'][label]=record
        print(label,z['mix'],[round(n,4) for n in z['net']],round(reg,4),round(special,4),
              round(head,4),record['substitutes'],flush=True)
    solve('ask',pool,[],0,True)
    solve('ask_joint',pool,[],0)
    independent,result['exclude_lis']=r.unique([x for x in rows+added if x.source!='LIS'],
                                               [x for x in rows+added if x.source=='LIS'])
    solve('independent',independent,[],0,True)
    for k in (1,2,3,4,5,6,8,10):
        solve('undated%d'%k,pool,prints,k,True)
        if k in (2,4,6,10):
            solve('joint%d'%k,pool,prints,k)
    for rate in (.96,.94):
        solve('discount%d'%round(100*rate),pool,prints,2,False,rate)
    return result
if __name__=='__main__':
    res=calculate(market(load(sys.argv[1:-4])),*[json.loads(read(p)) for p in sys.argv[-4:-1]])
    Path(sys.argv[-1]).write_text(json.dumps(res,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
