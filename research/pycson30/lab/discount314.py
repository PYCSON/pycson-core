"""Optimistic upper bounds with one or two movable discounts, all wear bands."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import zipfile
import numpy as np
import surface314 as s


def discount(rows,outputs,book):
    # Relaxing overlap between the two lists and the combined per-series cap
    # is safe for rejection. No basket can be certified by this function.
    base={g:s.curves(x) for g,x in rows.items()}
    reduced={g:s.curves([(a/2,b/2,w,name) for a,b,w,name in x]) for g,x in rows.items()}
    best=defaultdict(list)
    for lo,hi in s.ab.bands(outputs):
        data=s.outputs_at(outputs,book,(lo+hi)/2)
        offset=10*np.where(s.SLOPES>=0,float(hi),float(lo))*s.SLOPES-.99
        groups=[k for k,v in data.items() if v[1]>=s.FLOOR-1.e-8]
        if len(groups)<2:
            continue
        full=np.concatenate([data[k][0]-base[k] for k in groups],axis=-1)
        half=np.concatenate([data[k][0]-reduced[k] for k in groups],axis=-1)
        for k in (1,2):
            total=np.partition(full,k-10,axis=-1)[:,:,k-10:].sum(axis=-1)
            total+=np.partition(half,-k,axis=-1)[:,:,-k:].sum(axis=-1)
            bounds=total+offset[None,:]-np.array([[1],[1],[2]])*s.c.SITE
            for j,mode in enumerate(s.MODES):
                cap=float(np.min(bounds[j]))+1.e-5
                if np.isfinite(cap):
                    best[str(k)].append((cap,mode,float(lo),float(hi)))
    return {key:dict(best=max(series),to_check=sum(x[0]>=1 for x in series))
            for key,series in best.items()}


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for x in ('old312','old313','out'):
        ap.add_argument(x,type=Path)
    args=ap.parse_args()
    answer={}
    for code in 'DABC':
        v='313' if code=='D' else '312'
        with zipfile.ZipFile(args.old313 if code=='D' else args.old312) as z:
            answer[code]={}
            for group in s.ab.GROUPS:
                out=discount(*s.read(z,v,code,group))
                answer[code][group]=out
                print(code,group,*[(round(x['best'][0],4),x['to_check']) for x in out.values()],flush=True)
                args.out.write_text(json.dumps(answer,indent=2,allow_nan=False)+'\n',encoding='utf8')
