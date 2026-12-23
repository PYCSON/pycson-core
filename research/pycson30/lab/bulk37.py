"""Build a de-identified two-observation panel. Input from decode.cjs and public snapshot."""
from common import *
from email.utils import parsedate_to_datetime
from contextlib import ExitStack
def stream(p):
    with p.open(encoding='utf8')as f:
        for ln in f:
            i,n,p,w,seed,index,df,delivery=ln.rstrip().split('\t')
            yield int(i),n,int(p),w,seed,index,df
def panel(folder,ab='AB',stem='market'):
    cols={};allask={};best={};bids=[];times=[];info={}
    for u in ab:
        p=folder/u
        f=read(p.with_suffix('.json'))
        assert f['success'] and len(f['offers'])>1000
        times.append(datetime.fromtimestamp(f['timestamp'],timezone.utc).isoformat())
        bids.append({x['name']:x['max']for x in f['offers']if type(x.get('max'))is int and x['max']>0})
        counts=read(folder/(u+'_counts.json'))
        hdr=(folder/(u+'.txt')).read_text()
        stamp1=parsedate_to_datetime(re.findall('last-modified: (.*)',hdr,re.I)[-1]).isoformat()
        info[u]=dict(t=stamp1,bid=times[-1],counts=counts)
        assert abs((stamp(stamp1)-stamp(times[-1])).total_seconds())<125
        with (folder/(u+'.csv')).open(encoding='utf8',newline='')as f:
            r=csv.reader(f);head=next(r)
            assert head[:3]==['item_id','name','price']
            for row in r:
                n=row[1];v=int(row[2])
                if v>0:allask[n]=min(allask.get(n,10**15),v)
    assert len(set(times))==2 and stamp(info[ab[1]]['t'])>stamp(info[ab[0]]['t'])
    common=set(bids[0])&set(bids[1])&set(allask)
    top={n:min(allask[n],bids[0][n],bids[1][n])for n in sorted(common)}
    raw={n:[b[n]for b in bids]+[allask.get(n)]for n in sorted(common)}
    live=Counter();lost=Counter();fresh=Counter();cuts=Counter();hikes=Counter()
    a,b=[stream(folder/(u+'.tsv'))for u in ab];x=next(a,None);y=next(b,None)
    def kind(t):return I[unpack(t[1])[0]][0]+('_ST' if t[1].startswith(PFX) else '_Normal')
    with ExitStack() as stack:
        files={}
        while x or y:
            if not y or (x and x[0]<y[0]):
                lost[kind(x)]+=1;x=next(a,None);continue
            if not x or y[0]<x[0]:
                fresh[kind(y)]+=1;y=next(b,None);continue
            g=kind(x)
            if x[1]==y[1] and x[3:]==y[3:]:
                if g not in files:files[g]=stack.enter_context(gzip.open(LAB/(stem+'_'+g+'.tsv.gz'),'wt',compresslevel=3,encoding='utf8'))
                live[g]+=1
                if y[2]<x[2]:cuts[g]+=1
                if y[2]>x[2]:hikes[g]+=1
                files[g].write(f'{live[g]}\t{x[1]}\t{max(x[2],y[2])}\t{x[3]}\n')
            x=next(a,None);y=next(b,None)
    data=dict(info=info,live=live,lost=lost,fresh=fresh,cuts=cuts,hikes=hikes,top=top,raw=raw)
    dump(stem,data);print('stable',sum(live.values()),'top',len(top),live,flush=True)
def fetch(g,stem='market'):
    with gzip.open(LAB/(stem+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
        for ln in f:
            i,n,p,w=ln.strip().split('\t')
            yield item('manual',i,i,n,w,int(p))
if __name__=='__main__':panel(Path(sys.argv[1]))
