"""Read-only targeted refresh of the shortlisted series. Preserve within-run anonymous IDs."""
from cost37 import *
import io34,collector
SEED=load(ROOT/'seed37.gz')
for key,c in SEED.items():
    CONFIG[key]=c;FORM[key]='PYCSON37'
def rotation(conf,j,last=(),limit=16):
    """At least half the slots explore unseen exteriors cyclically. Only past picks can promote a name."""
    hot=conf['hot'];names=conf['search']
    core=list(dict.fromkeys(list(last)+hot))[:limit//2]
    span=min(len(names),limit//2)
    return list(dict.fromkeys(core+[names[(span*j+t)%len(names)]for t in range(span)]+hot))[:limit]
def trim(cache,conf,priority,limit=3700):
    if len(cache)<=limit:return cache
    buckets=defaultdict(list);keep={}
    for i,v in cache.items():
        if i in conf['d']:continue
        if i in priority:keep[i]=v
        else:buckets[v[1]].append(i)
    # Round-robin between names. Protect low wear and cheaper listings.
    for n,ids in buckets.items():
        low=sorted(ids,key=lambda i:(float(cache[i][2]),cache[i][0],i))
        cheap=sorted(ids,key=lambda i:(cache[i][0],float(cache[i][2]),i))
        buckets[n]=list(dict.fromkeys(i for x in zip(cheap,low)for i in x))
    for k in range(max(map(len,buckets.values()),default=0)):
        for n in sorted(buckets):
            if len(keep)>=limit:return keep
            if len(buckets[n])>k:
                i=buckets[n][k];keep[i]=cache[i]
    return keep
def collect37(key,mode,cache,labels,tags,notify,stop,j=0,prev=None):
    conf=SEED[mode];start=collector.now().isoformat();pace=collector.Pace(notify,stop)
    protect=set();last=[]
    if prev:
        ids=set(prev.get('nom',[]))|set((prev.get('pick') or {}).get('d',{})) if 'nom' in prev and 'watch' in prev else {i for k in ('app','bank') if (v:=prev[k]['plan']) for i in v['ids']}
        protect={i for i,r in labels.items()if r in ids}
        last=prev.get('watch',[])+[prev['active'][i].full for i in sorted(ids)]
    look=rotation(conf,j,last)
    added,skips=discover(key,{**conf,'search':look},cache,notify,stop,pace)
    new=sum(i not in cache and i not in conf['d'] for i in added)
    keep=trim({**cache,**added},conf,protect|set(added))
    cache.clear();cache.update(keep)
    allrows={**keep,**conf['d']}
    s=collector.acquire(key,allrows,conf['books'],notify,stop,tags,pace)
    def ref(i):return labels.setdefault(i,str(len(labels)+1))
    s['frame']['d']={ref(i):v[:3] for i,v in sorted(s['frame']['d'].items())}
    s.update(format=FORM[mode],mode=mode,fixed={'cash':[ref(i)for i in conf['ref']['cash']]},discovery=dict(start=start,valid=len(added),ignored=skips,
        watch=len(allrows),new=new,names=len(look),possible=len(conf['search']),retries429=pace.retries,requests=pace.count))
    return s
