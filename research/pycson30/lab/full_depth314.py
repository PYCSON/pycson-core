"""Offline research reproducer. Two private replay packages in, aggregates out.
No price data is fetched. Third-rank estimates are deliberately conditional.
"""
from pathlib import Path
import argparse
import gzip
import json
import zipfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from core314 import EXITS
import ceiling314 as ce
from verify_depth314 import solve

COLLECTIONS=dict(zip('FAMZKH',('Arabesque','Clutch','Snakebite','Kilowatt','Fever','Fracture')))


def read_member(z,path):
    node=z.getinfo(path)
    if node.file_size>14000000:
        raise ValueError('unexpected size')
    data=z.read(node)
    if path.endswith('.gz'):
        import io
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            data=stream.read(40000001)
            if len(data)>40000000:
                raise ValueError('unexpected size')
    return data


def panel(path,version,code):
    root='PYCSON_'+version+'_replay/'
    with zipfile.ZipFile(path) as z:
        schema=json.loads(read_member(z,root+'app/schema.json'))
        allrows=read_member(z,root+'lab/'+code+'312_Cla_Normal.gz').decode()
        top=json.loads(read_member(z,root+'lab/pair312'+code+'.gz'))['top']
        previous=json.loads(read_member(z,root+'lab/earlier312.gz'))['top']
    m={n:(s,lo/100,hi/100) for t,col,ins,outs in schema if t=='Cla'
       for s,stem in COLLECTIONS.items() if col=='The '+stem+' Collection' for n,lo,hi in ins}
    assert len(m)==17
    book={}
    for s,names in EXITS.items():
        for j,n in enumerate(names):
            name=n+' (Field-Tested)'
            if s in ('H','K'):
                # Upper quote used as a *ceiling* for each rank, not three orders.
                assert not previous.get(name)
                ceiling=[top[name]]*3
            else:
                ceiling=[min(v,top[name]) for v in previous[name][:3]]
            assert len(ceiling)==3
            book[s+str(j)]=[x/1000 for x in ceiling]
    rows=[]
    signatures={}
    for line in allrows.splitlines():
        i,name,w,p,q,r=line.split('\t')
        base=name.split(' (')[0]
        if base not in m:continue
        s,lo,hi=m[base]
        wear=(float(w)-lo)/(hi-lo)
        if int(p):
            rows.append((s,i,'W',int(p)/1000,wear))
        if int(q) and float(r)>=90:
            rows.append((s,i,'Market',int(q)/1000,wear))
        signatures[i]=(name,float(w))
    return rows,book,signatures


def evaluate(rows,book,sig):
    res=ce.bounds(rows,book)
    ranked=sorted(res['records'],key=lambda a:-a['third_max'])
    results=[]
    tried=0
    for case in ranked:
        if case['third_max']<0 and any(a['in_band'] and a['ev']>case['third_max'] for a in results):
            break
        raw=solve(rows,book,case['mix'])
        tried+=1
        if raw is not None:
            assert raw['ev']<case['third_max']+1e-5 and raw['in_band']
            results.append(raw)
    best=max(results,key=lambda a:a['ev'])
    pos=[a for a in results if a['ev']>0]
    assert all(a['upper']<0 or a['ev']>0 for a in results)
    ids={x[1]for x in rows}
    summary=dict(variants=len({sig[i][0] for i in ids}),assets=len(ids),
                 mixes=len(ranked),solver_calls=tried,nonnegative_ceiling=sum(x['third_max']>=0 for x in ranked),
                 positive_mixes=len(pos),best_mix=best['mix'],hybrid_model_ev=best['ev'],peak=best['peak'],
                 gate_upper=ce.best(res)['margin'],no_arabesque_third_upper=ce.best(res,'third_max','F')['third_max'])
    no_falak=ce.bounds([v for v in rows if not sig[v[1]][0].startswith('M4A4 | Falak (')],book)
    summary['no_falak_third_upper']=ce.best(no_falak,'third_max')['third_max']
    summary['gate_underlying_mix']=ce.best(res)['mix']
    summary['no_arabesque_mix']=ce.best(res,'third_max','F')['mix']
    summary['required_uniform_ask_drop_usd_at_least']=-summary['gate_upper']/(10*ce.BUY)
    if not pos:return summary,set(),set()
    def tolerance(a):
        # Equal dollar drop in the two Fracture exits vs. the historical public ceiling.
        h=next(int(x[1:]) for x in a['mix'].split() if x[0]=='H')
        return a['ev']/(ce.SELL*h/10)
    summary['best_fracture_per_exit_drop_to_zero']=tolerance(best)
    summary['max_fracture_per_exit_drop_to_zero']=max(map(tolerance,pos))
    common=set.intersection(*[{x[1] for x in a['chosen'] if x[0]=='F'} for a in pos])
    assert all(sig[i][0].startswith('M4A4 | Falak (') for i in common)
    def remove(blocked):
        smaller=[v for v in rows if v[1] not in blocked]
        opts=[solve(smaller,book,a['mix']) for a in pos]
        return any(v and v['in_band'] and v['ev']>0 for v in opts), all(not v or v['upper']<0 for v in opts)
    essential=set()
    for i in common:
        survives,ruled_out=remove({i})
        assert survives!=ruled_out
        if ruled_out:essential.add(i)
    summary.update(common_F=len(common),individually_required=len(essential),
                   other_common_removed_together_block=remove(common-essential)[1],
                   removal_all_six_upper=ce.best(ce.bounds([v for v in rows if v[1] not in common],book),'third_max')['third_max'],
                   all_use_fracture=all('H' in a['mix'] for a in pos),
                   min_peak=min(a['peak'] for a in pos))
    return summary,{sig[i] for i in common},{sig[i] for i in essential}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('replay312',type=Path)
    p.add_argument('replay313',type=Path)
    args=p.parse_args()
    output={}
    signatures=[]
    essential=[]
    for code in 'ABCD':
        path,version=(args.replay313,'313') if code=='D' else (args.replay312,'312')
        output[code],common,required=evaluate(*panel(path,version,code))
        if common:signatures.append(common)
        if required:essential.append(required)
    output['shared_wear_signatures_across_positive_panels']=len(set.intersection(*signatures)) if signatures else 0
    output['shared_essential_falak_signatures']=len(set.intersection(*essential)) if essential else 0
    print(json.dumps(output,indent=2))


if __name__=='__main__':
    main()
