"""Independent public stream and optional, serial account-priced snapshots."""
from datetime import datetime
import math
from pathlib import Path
from queue import Queue, Full, Empty
import random
import re
from threading import Thread, Event
import time

import collector as wx
import feed316
import stream316
import journal316 as log
from journal316 import UserError, home, export


def mark(k,reason='',value=0,**kw):
    return dict(kind=k,ts=time.time(),reason=reason,value=value,**kw)


class Bus:
    """Bound the tape queue. Count overflow and invalidate price comparisons."""
    def __init__(self):
        self.q=Queue(maxsize=8192)
        self.abort=Event()
        self.dropped=0
        self.after_loss=False

    def put(self,v):
        if v['kind'] in log.PRICE_EVENTS:
            try:
                self.q.put_nowait(dict(v,after_loss=True) if self.after_loss else v)
                self.after_loss=False
            except Full:
                self.after_loss=True
                self.dropped+=1  # Only the stream thread increments.
            return
        while not self.abort.is_set():
            try:
                self.q.put(v,timeout=.3)
                return
            except Full:pass


def public(stop,bus):
    failures=0
    while not stop.is_set():
        start=time.monotonic()
        bus.put(mark('connecting'))
        code='DISCONNECTED'
        try:
            stream316.listen(stop,bus.put,log.NAMES)
        except stream316.StreamError as ex:
            code=str(ex)
            if code not in ('MISSING_WEBSOCKETS','OFFLINE_FIXTURE','HANDSHAKE','HEARTBEAT',
                            'NO_TRAFFIC','PROTOCOL','DISCONNECTED','STREAM_CONNECT'):
                code='STREAM_CONNECT'
        except Exception:code='STREAM_CONNECT'
        if stop.is_set():return
        if time.monotonic()-start>=120:failures=0
        if code in ('OFFLINE_FIXTURE','MISSING_WEBSOCKETS'):
            bus.put(mark('stream_disabled',code))
            return
        wait=min(120,3*2**min(6,failures))+random.randrange(3)
        bus.put(mark('disconnected',code,wait))
        failures+=1
        if stop.wait(wait):return


def safe_error(ex):
    code=str(ex) if isinstance(ex,wx.Problem) else 'INTERNAL'
    if code in ('CONNECT','TIMEOUT','TLS','TLS_CERT','REFUSED','OFFLINE_FIXTURE','CREDENTIALS','SCHEMA',
                'BATCH_SCHEMA','TOO_SLOW','CLOCK','BOOK_LIMIT','OWN_INCOMPLETE','ORDER_DUPLICATE'):
        return code
    return code if re.fullmatch(r'HTTP_[1-5][0-9]{2}',code) else 'INTERNAL'


def snapshots(key,period,cooldown,stop,bus,feed_module=feed316):
    """No catch-up bursts. A stream failure doesn't touch HTTP and vice versa."""
    try:feed=feed_module.Feed(key,stop)
    except Exception:
        bus.put(mark('http_error','CREDENTIALS'))
        return
    wait=max(0,math.ceil(cooldown/1000-time.time()))
    if wait:
        bus.put(mark('http_wait','HTTP_429',wait))
        if stop.wait(wait):return
    failures=0
    tls_failures=0
    while not stop.is_set():
        start=time.monotonic()
        for side in ('asks','bids'):
            if stop.is_set():return
            bus.put(mark('fetching',side))
            try:
                data=getattr(feed,side)()
                bus.put(mark(side,data=data))
            except wx.Limited as ex:
                wait=max(260,math.ceil(ex.seconds))
                bus.put(mark('cooldown','HTTP_429',log.ms(time.time()+wait)))
                bus.put(mark('http_error','HTTP_429',wait))
                break
            except Exception as ex:
                if stop.is_set():return
                code=safe_error(ex)
                # Retry a whole scan, never a lone book after a long gap.
                # No partial data or certificate exceptions are accepted.
                if code == 'TLS':
                    tls_failures += 1
                    if tls_failures <= 3:
                        wait = max(period, (60, 120, 300)[tls_failures-1])
                        bus.put(mark('http_error', code, wait))
                        break
                if code in ('CREDENTIALS','REFUSED','HTTP_401','HTTP_403','OFFLINE_FIXTURE','TLS_CERT','TLS'):
                    bus.put(mark('http_error',code))
                    return
                failures+=1
                wait=max(period,min(900,30*2**min(5,failures)))
                bus.put(mark('http_error',code,wait))
                break
        else:
            failures=0
            tls_failures=0
            wait=max(4,math.ceil(period-(time.monotonic()-start)))
            bus.put(mark('http_wait','OK',wait))
        if stop.wait(wait):return


class Status:
    def __init__(self,with_http):
        self.stream='等待连接'
        self.http='准备请求' if with_http else '未启用，当前只收公开动态'
        self.last_signal=None
        self.until=0
        self.last_http={}
        self.confirmed=False

    def change(self,v):
        k=v['kind']
        code=v.get('reason','')
        seconds=v.get('value',0)
        if k=='subscribed':
            self.confirmed=False
            self.stream='已发送订阅，等待首条市场动态'
        elif k=='connecting':self.stream='正在连接公开行情'
        elif k=='traffic' and v['seen']:
            self.confirmed=True
            self.last_signal=time.monotonic()
            self.stream='正在接收 · 最近一段收到 {:,} 条全市场动态'.format(v['seen'])
        elif k=='stream_disabled':
            self.stream='连接组件缺失，请重新完整解压压缩包' if code=='MISSING_WEBSOCKETS' else '离线测试'
        elif k=='disconnected':
            self.confirmed=False
            self.stream=f'连接中断 · {code} · {seconds} 秒后重连'
        elif k=='fetching':
            self.until=0
            self.http='正在重新搜索挂牌' if code=='asks' else '正在核对产物求购'
        elif k in ('asks','bids'):
            data=v['data']
            self.last_http[k]=len(data['rows' if k=='asks' else 'orders'])
        elif k in ('http_wait','http_error'):
            self.until=time.monotonic()+seconds if seconds else 0
            if code=='OK':
                self.http='本轮挂牌 {} 件 · 买单 {} 条'.format(self.last_http['asks'],self.last_http['bids'])
                if not all(self.last_http.values()):self.http+=' · 样本不足'
            else:
                prefix='限流' if code=='HTTP_429' else '请求失败'
                self.http=f'{prefix} · {code}'
                if code=='TLS_CERT':
                    self.http='TLS_CERT · 证书校验失败，快照已停。请检查系统时间和网络。'
                elif code=='TLS' and not seconds:
                    self.http='TLS · 重试 3 次仍失败，快照已停。请检查网络后重启观察。'
                elif not seconds:self.http+=' · 快照已停，请检查权限和网络'
        elif k=='clock_gap':
            self.confirmed=False
            self.stream='时钟或运行有中断，等待新数据'

    def display(self,journal):
        all_counts=journal.before+journal.stats
        t=time.monotonic()
        http=self.http
        if t<self.until:http+=f' · 约 {math.ceil(self.until-t)} 秒后重试或更新'
        public_msg=self.stream
        if self.confirmed and t-self.last_signal>12:public_msg='等待新的全市场动态'
        last=(datetime.fromtimestamp(journal.last_ms/1000).strftime('%m-%d %H:%M:%S')
              if journal.last_ms is not None else '尚无关注动态')
        note=journal.note
        if not journal.stats['asks'] and not journal.stats['bids'] and journal.stats['saved']:
            note=f"本次可比降价 {journal.stats['drops']:,} 次 · 缺磨损 {journal.stats['without_wear']:,} 条。移除不代表成交。"
        return dict(stream=public_msg,http=http,last=last,note=note,size=log.db_mb(journal.folder),
                    session=journal.stats['saved'],**{k:all_counts[k] for k in (
                      'seen','saved','new','update','removed','lost','asks','bids')})


def record(journal,key,period,stop,send,feed_module=feed316):
    bus=Bus()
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


def run(folder,key,interval,stop,send,feed_module=feed316):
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
