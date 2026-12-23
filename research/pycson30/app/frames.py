"""Read only relevant public listings, strip all owner and account data."""
from depth import *
import gzip
from decimal import Decimal
def save(p,d):
    with gzip.open(p,'wt',encoding='utf8',compresslevel=4) as f:json.dump(d,f,ensure_ascii=False,separators=(',',':'))
def load(p):
    with gzip.open(p,'rt',encoding='utf8') as f:return json.load(f)
def read(p):return json.loads(Path(p).read_text('utf8'))
def frame(path,names):
    p=Path(path)
    ok={(t,c,st) for (t,c),out in O.items() for st in (False,True) if all(any(name((PFX if st else '')+n,b) in names for b in BANDS) for n,_,_ in out)}
    b=read(p/'bid.json')
    require(b['success'],'bad bids')
    cap={x['name']:int(x['max']) for x in b['offers'] if x['name'] in names and x.get('max',0)>0}
    d={}
    with (p/'live.tsv').open(encoding='utf8') as f:
        for line in f:
            k,n,v,w,s,i,g,ship=line.strip().split('\t')
            st=n.startswith(PFX)
            pn=n.removeprefix(PFX).rsplit(' (',1)[0]
            t,c=I[pn][:2]
            if (t,c,st) in ok:
                require(k not in d,'duplicate')
                d[k]=[int(v),n,format(Decimal(w),'f'),int(s),int(i),int(g)]
    return dict(meta=read(p/'meta.json'),cap=cap,d=d)
def join(a,b):
    require(a['meta']['ask']['sha256']!=b['meta']['ask']['sha256'],'repeat ask snapshot')
    d={k:[max(v[0],a['d'][k][0]),*v[1:]] for k,v in b['d'].items() if k in a['d'] and v[1:]==a['d'][k][1:]}
    cap={k:min(v,b['cap'].get(k,0)) for k,v in a['cap'].items()}
    return dict(cap=cap,d=d)
def groups(frame):
    out=defaultdict(list)
    for k,(v,n,w,*_) in frame['d'].items():
        x=item('waxpeer',k,k,n,w,v)
        out[x.tier+('_ST' if x.st else '_Normal')].append(x)
    return out
