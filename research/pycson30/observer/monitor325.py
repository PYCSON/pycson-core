"""Use the existing recorder with a single per-run watch shared by both workers."""
from threading import Thread
import time
import math
from pathlib import Path
from queue import Empty
import monitor316 as original
from monitor316 import (public, snapshots, mark, Status, log, stream316, UserError, home, export)
import follow325

class Bus(original.Bus):
    def __init__(self,session):
        super().__init__()
        self.session=session

    def put(self,v):
        super().put(v)
        if self.session is not None:
            if self.after_loss:
                self.session.watch.observe(dict(kind='lost'))
            else:
                self.session.watch.observe(v)

def record(journal,key,period,stop,send,feed_module=follow325):
    feed_module=feed_module.Session() if key else None
    bus=Bus(feed_module)
    status=Status(bool(key))
    jobs=[Thread(target=public,args=(stop,bus),daemon=True)]
    if key:jobs.append(Thread(target=snapshots,args=(key,period,journal.cooldown,stop,bus,feed_module),daemon=True))
    send(status.display(journal))
    lost=0
    last=time.time()
    next_disk=next_ui=last_write=0.
    try:
        for job in jobs:job.start()
        while True:
            done=not any(j.is_alive() for j in jobs)
            batch=[]
            until=time.monotonic()+(.0 if done else .40)
            while len(batch)<1500:
                try:batch.append(bus.q.get(timeout=max(0.,until-time.monotonic())))
                except Empty:break
            t=time.monotonic()
            now=time.time()
            if not 0<=now-last<12:
                batch.insert(0,mark('clock_gap',value=abs(log.ms(now-last))))
                if feed_module is not None:feed_module.watch.observe(batch[0])
            last=now
            if t>=next_disk:
                log.room(journal.folder)
                next_disk=t+15
            pending=bus.dropped
            if pending>lost:
                batch.append(mark('lost',value=pending-lost))
                lost=pending
            for msg in batch:status.change(msg)
            if batch or t-last_write>=5:
                journal.batch(batch)
                last_write=t
            if done or t>=next_ui:
                send(status.display(journal))
                next_ui=t+1
            if done and bus.q.empty():
                if not stop.is_set():raise UserError('采集通道未能启动。请完整解压并检查网络。')
                return
    finally:
        stop.set()
        bus.abort.set()
        for job in jobs:
            if job.is_alive():job.join(timeout=1.)


def run(folder,key,interval,stop,send,feed_module=follow325):
    if interval not in (60,120,300):raise UserError('快照间隔无效。')
    if stream316.OFFLINE.exists():raise UserError('离线测试目录不能启动采集。')
    if set(feed_module.INPUTS+feed_module.OUTPUTS)-log.NAMES:raise UserError('品名配置不完整。')
    try:
        with log.sole_writer(folder):
            journal=log.Journal(Path(folder),bool(key),interval)
            ok=False
            try:
                record(journal,key,interval,stop,send,feed_module)
                ok=True
            finally:journal.close(ok)
    except (OSError,log.sqlite3.Error):
        raise UserError('数据目录不可用或写入失败，采集已停止。请保留原库，检查磁盘空间和目录权限。') from None
