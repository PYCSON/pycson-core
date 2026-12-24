"""Test fixed counts with an actual basket. No substitution of top for rank 3."""
from collections import Counter
from pathlib import Path
import argparse
import json
import zipfile
import surface314 as s
import target314 as model


def pool(profile,rows,watch=False):
    selected=[]
    for g in profile['allocation']:
        for j,(w,m,wear,name) in enumerate(rows['The '+g+' Collection']):
            if watch and name not in profile['inputs']:
                continue
            for site,amount in zip(['W','Market'],[w,m]):
                if amount<1.e6:
                    selected.append((g,(g,j),site,amount,wear,name))
    return selected


def evaluate(profile,rows,books,watch=False):
    inventory=pool(profile,rows,watch)
    result=model.plan(inventory,profile['allocation'],*model.limits(profile),budget=250000)
    picked=result.pop('chosen')
    if picked:
        value=model.mark(profile,picked,books)
        result.update(value,items=dict(Counter(x[-1] for x in picked)),half=model.stress(picked,0),
                      venues=dict(Counter(x[2] for x in picked)))
    return result


def compare(profile,rows,books):
    inventory=pool(profile,rows,False)
    result={}
    for mode in ('W','Market'):
        selected=[x for x in inventory if x[2]==mode]
        trial=model.plan(selected,profile['allocation'],*model.limits(profile),budget=400000)
        trial.pop('chosen')
        result[mode]=trial
    return result


def historical_depth(old39):
    """Do not mix clocks. Reprice two named exit profiles on 3.9 supply only."""
    import rolling314 as ro
    data=[]
    groups={'D':'Danger Zone','G':'Gallery','P':'Prisma 2'}
    for fr in ro.load(old39)[2]:
        trial={}
        for label in ('prisma','gallery'):
            profile=model.PROFILES[label]
            limits=model.limits(profile)
            rows=[(groups[x.group],x.key,'W',x.price,x.wear,x.key.split('#')[0])
                  for x in fr.items.values() if x.group in groups]
            result=model.plan(rows,profile['allocation'],*limits,budget=250000)
            picked=result.pop('chosen')
            if picked:
                result.update(model.mark(profile,picked,fr.prices),
                              items=dict(Counter(x[-1] for x in picked)),half=model.stress(picked,0))
            else:
                result['net']=None
            result['bids']={n:fr.prices.get(n,[]) for n in profile['outputs']}
            trial[label]=result
        data.append(trial)
    return data


def run(old312,old313,path):
    out={}
    for code in 'DCAB':
        v='313' if code=='D' else '312'
        with zipfile.ZipFile(old313 if code=='D' else old312) as z:
            out[code]={}
            for group in ['Res_ST','Cla_ST','Cla_Normal']:
                rows,_,book=s.read(z,v,code,group)
                for name,p in model.PROFILES.items():
                    if p['group']!=group:
                        continue
                    one={k:[book[k]/1000] for k in p['outputs'] if k in book}
                    rec={key:evaluate(p,rows,one,key=='watch') for key in ('watch','all')}
                    rec['all']['single']=compare(p,rows,one)
                    rec['all']['top']=[one[n][0] for n in p['outputs']]
                    out[code][name]=rec
                    print(code,name,*[(round(r['net'][0],5) if r.get('net') else None,r['complete'],r['visits']) for r in rec.values()],flush=True)
        path.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n',encoding='utf8')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ['old312','old313','path']:
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    run(args.old312,args.old313,args.path)
