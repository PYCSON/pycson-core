"""Replay 3.9 with a subset of covered names. Do not infer depth for other markets."""
from pathlib import Path
import argparse,json,zipfile
import ladder314 as ladder
import flex314 as flex


def replay(sample,schema):
    _,_,books,known=ladder.unpack(sample,schema)
    p=flex.SETS['pink']
    rows=[flex.m.material(p,n,float(raw),'W',price/1000)
          for price,n,raw in sample['frame']['d'].values() if n in p['inputs']]
    bids={n:books.get(n,[])[:5] for n in p['outputs']}
    r=flex.evaluate('pink',rows,bids,known,0.)
    out=dict(retained=len(rows),status=r['status'],covered=r['coverage'],budget_complete=r['complete'],
             count=r['possible'],priced=r['priced'])
    for key in ('best_third','best_gate'):
        value=r[key]
        if value:
            out[key]={k:value[k] for k in ('net','mean','mix','minimum','half_savings','peak')}
    return out


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ('schema','infile','outfile'):
        ap.add_argument(k,type=Path)
    args=ap.parse_args()
    with zipfile.ZipFile(args.schema) as z:
        schema=json.loads(z.read('PYCSON_313_replay/app/schema.json'))
    values=[]
    for sample in json.loads(args.infile.read_text(encoding='utf-8-sig'))['samples']:
        r=replay(sample,schema)
        values.append(r)
        print(r['status'],r['count'],r['priced'],r.get('best_third',{}).get('net'),flush=True)
        args.outfile.write_text(json.dumps(values,indent=2,allow_nan=False)+'\n')
