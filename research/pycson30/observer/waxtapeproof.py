"""Veto a one-shot recheck if even a relaxed ten can reach W0.
No live quote or identifier leaves this worker. Evidence is local receipt only.
"""
import struct
import time
import join,ten


class Prefix:
    """Called only while the shared Watch lock is held. The public stream
    emits traffic in order, after all preceding locally received quotes."""
    def __init__(self):
        self.last=self.marker=0
        self.valid=True
        self.arrivals=[]

    def observe(self,event):
        k=event['kind']
        if not self.valid:return
        if k in join.BAD or event.get('after_loss'):
            self.valid=False
            return
        if k not in ('traffic','new','removed','update'):return
        t=event.get('ts')
        if type(t) not in (int,float) or not 0<t<10**11 or int(t*1000)<self.last:
            self.valid=False
            return
        self.last=int(t*1000)
        if k=='traffic':
            if event.get('invalid')!=0 or type(event.get('seen')) is not int or event['seen']<=0:
                self.valid=False
            else:self.marker=self.last
        elif k=='new' and event['name'] in join.SPECS:
            if len(self.arrivals)>=1000:self.valid=False
            else:self.arrivals.append((self.last,event['name'],event.get('wear'),event.get('delivery')))

    def read(self,cut,end):
        if not self.valid or not cut<self.marker<=end:return None
        return tuple(r[1:] for r in self.arrivals if r[0]<=cut)


def impossible(pool,full,seconds=.12):
    # Search for existence, never optimize price. A timeout protects W0.
    deadline=time.perf_counter()+seconds
    try:
        finder=ten.Finder(pool)
        for lo,hi in full:
            for g in range(1,10):
                if finder.minimum(g,lo,hi,deadline):return False
    except ten.Incomplete:
        return False
    return time.perf_counter()<=deadline


def request(feed,stamp,full):
    cut=stamp[0]-1001
    watch=getattr(feed,'watch',None)
    if not hasattr(watch,'prefix_at'):return False
    fresh=watch.prefix_at(cut,stamp[1])
    if fresh is None:return False
    pool=[]
    def add(name,w,d,held):
        shape=join.shape([name,None,1,w,None,None,d],{name:name})
        if shape:
            g,x,skin,bits=shape
            pool.append(ten.Lot(str(len(pool)),g,1,x,held,(skin,bits),1,None,0,0,'B' if held else 'tape'))
    # Count all B as potentially held, even new, repriced or withdrawn rows.
    # Keep new quotes even after deletes. Only an impossibility can be used.
    for name,w,_,_,_,d in feed.cur_prices.values():add(name,w,d,True)
    for name,w,d in fresh:
        if type(w) not in (int,float) or not 0<=w<=1 or d is None:return False
        add(name,struct.unpack('>f',struct.pack('>f',w))[0],d,False)
    return impossible(pool,full)


def replay(db,pin,q,gaps):
    import waxscan as s
    first,end,_=q['pages'][0][1]
    cut=first-1001
    # Require independent evidence of the receiver passing the W0 cutoff.
    mark=db.execute("SELECT max(ms) FROM health WHERE sid=? AND kind='traffic' "
                    "AND value>0 AND ms>? AND ms<=?",(pin.sid,cut,end)).fetchone()[0]
    if mark is None:raise s.Skip('refresh_uncovered_cut')
    s.health(db,pin.sid,pin.end,mark)
    pool,meta=ten.material(db,pin,cut)
    full=[(lo,hi) for lo,hi,n in gaps if not n]
    if not impossible(pool,full):raise s.Skip('refresh_possible_or_unresolved')
    return dict(w0_full_bands=len(full),w0_cut_ms=cut,traffic_past_cut_ms=mark-cut,
                w0_material=len(pool),w0_tape=meta['tape_only_fills'],w0_no_fit=True)
