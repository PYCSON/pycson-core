"""Hint a grouped listing request with public arrivals. A hint is never a quote."""
from collections import Counter
from threading import Lock
import struct
from verify import check


class Hints:
    def __init__(self,names):
        self.names=frozenset(names)
        self.lock=Lock()
        self.reset(None,None)

    def reset(self,after,epoch):
        with self.lock:
            self.after,self.epoch=after,epoch
            self.rows={}
            self.overflow=False

    def observe(self,event):
        if event.get('name') not in self.names:return
        kind=event['kind']
        if kind not in ('new','update','removed'):return
        with self.lock:
            if self.after is None or self.overflow or event['ts']<=self.after:return
            key=event['id']
            if key not in self.rows:
                if len(self.rows)>=512:
                    self.rows.clear()
                    self.overflow=True
                    return
                self.rows[key]=event.copy() if kind=='new' else None
            else:
                old=self.rows[key]
                if (not old or kind!='update' or old['name']!=event['name']
                    or event['ts']<old['ts'] or not matches(old,event)):
                    self.rows[key]=None
                    return
                for k in ('wear','paint'):
                    if event.get(k) is not None:old[k]=event[k]
                old.update(ts=event['ts'],mills=event['mills'])
            if event.get('delivery') not in ('regular','instant','unknown'):
                self.rows[key]=None

    def take(self,now,epoch,refs):
        with self.lock:
            rows,self.rows=self.rows,{}
            after,self.after=self.after,None
            if self.overflow or epoch!=self.epoch or after is None or not 0<now-after<=150:
                return {}
        counts=Counter(r['name'] for r in refs.values())
        result={}
        for r in sorted((r for r in rows.values() if r and r['ts']<now),
                        key=lambda r:(r['mills'],-r['ts'],r['id'])):
            key,name=r['id'],r['name']
            if key in refs or counts[name]>=50:continue
            counts[name]+=1
            result[key]=r
        return result


def matches(hint,row):
    a,b=hint.get('wear'),row.get('wear')
    return ((a is None or b is None or struct.pack('!f',a)==struct.pack('!f',b))
            and (hint.get('paint') is None or hint['paint']==row.get('paint',hint['paint'])))


def bind(bus,names):
    # Called once, before the collector starts either thread.
    hints=Hints(names)
    put=bus.put
    def forward(event):
        hints.observe(event)
        put(event)
    bus.put=forward
    return hints


def screen(result,hints,alias):
    keep=[]
    accepted=[]
    for row in result['rows']:
        hint=hints.get(row['id'])
        if hint:
            if not matches(hint,row):
                result['coverage'][row['name']]['accepted']-=1
                continue
            accepted.append(alias('item',row['id']).hex())
        keep.append(row)
    result['rows']=keep
    return dict(requested=len(hints),accepted=accepted)


def report(trace,frames,chosen,selected,read):
    a,_,b=frames
    count=trace['requested']
    keys=trace['accepted']
    check(type(count) is int and type(keys) is list and len(set(keys))==len(keys)<=count<=150)
    ids=set(keys)
    check(ids<=read('asks',b[5],b[6]).keys() and ids.isdisjoint(read('asks',a[5],a[6])))
    check(not any(r.key in ids for r in chosen))
    return dict(requested=count,verified_at_B=len(ids),
                selected=sum(r.key in ids for r in selected))
