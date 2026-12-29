"""Local observation history. UTC epoch ms at receipt, prices USD thousandths."""
from collections import Counter, OrderedDict
from contextlib import contextmanager, closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import time
from zipfile import ZipFile, ZIP_DEFLATED
import zlib


class UserError(Exception):
    """Fixed safe messages only."""


def catalog():
    groups=json.loads(Path(__file__).with_name('scope316.json').read_text(encoding='utf8'))
    names={}
    grades=('Factory New','Minimal Wear','Field-Tested','Well-Worn','Battle-Scarred')
    edges=(0,7,15,38,45,100)
    for group,sides in groups.items():
        for side,items in sides.items():
            for base,lo,hi in items:
                for grade,a,b in zip(grades,edges,edges[1:]):
                    if max(lo,a)>=min(hi,b):continue
                    for prefix in ('','StatTrak™ '):
                        name=prefix+base+' ('+grade+')'
                        if name in names:raise ValueError('ambiguous catalog')
                        names[name]=(group,side)
    return names


SCOPE=catalog()
NAMES=frozenset(SCOPE)
PRICE_EVENTS=('new','update','removed')
DELIVERY=('unknown','instant','regular','manual','hold')
SCHEMA="""
CREATE TABLE IF NOT EXISTS setting(k TEXT PRIMARY KEY,v BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS instrument(n INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS session(
 sid INTEGER PRIMARY KEY, start_ms INTEGER, heartbeat_ms INTEGER, end_ms INTEGER,
 state TEXT, with_http INTEGER, period_s INTEGER, counters TEXT);
CREATE TABLE IF NOT EXISTS tape(
 seq INTEGER PRIMARY KEY, sid INTEGER, ms INTEGER, n INTEGER, item BLOB, kind TEXT,
 mills INTEGER, wear REAL, delivery TEXT, paint INTEGER, change_mills INTEGER);
CREATE INDEX IF NOT EXISTS tape_time ON tape(ms);
CREATE TABLE IF NOT EXISTS scan(
 seq INTEGER PRIMARY KEY, sid INTEGER, start_ms INTEGER, end_ms INTEGER, kind TEXT,
 calls INTEGER, size INTEGER, packed BLOB);
CREATE TABLE IF NOT EXISTS health(
 seq INTEGER PRIMARY KEY, sid INTEGER, ms INTEGER, kind TEXT, reason TEXT, value INTEGER);
CREATE INDEX IF NOT EXISTS health_time ON health(ms);
"""
DB='observations316.sqlite3'


def home():
    return Path(os.environ.get('LOCALAPPDATA') or Path.home())/'PYCSON'/'Market316'


def room(folder):
    if shutil.disk_usage(folder).free<512*1024**2:
        raise UserError('磁盘可用空间不足 512 MB，已暂停。原记录保留。')


@contextmanager
def sole_writer(folder):
    """Automatically released on crash."""
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/'recorder.lock').open('a+b') as f:
        if not f.tell():
            f.write(b'0')
            f.flush()
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            raise UserError('已有窗口在采集，或目录被占用。请保留一个采集窗口。') from None
        yield


def ms(t):
    return int(t*1000)


def compact(data):
    return json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def totals(db):
    overall=Counter()
    for counts, in db.execute('SELECT counters FROM session'):
        overall.update(json.loads(counts))
    return overall


def db_mb(folder):
    return round(sum(p.stat().st_size for p in Path(folder).glob(DB+'*') if p.is_file())/2**20,2)


class Journal:
    """Use inside sole_writer. The writer thread owns this connection."""
    def __init__(self,folder,with_http,period):
        self.folder=Path(folder)
        room(folder)
        self.db=db=sqlite3.connect(self.folder/DB,timeout=5)
        try:
            if db.execute('PRAGMA user_version').fetchone()[0] not in (0,316):
                raise UserError('数据文件版本不兼容。为保留历史已停止。')
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('PRAGMA synchronous=FULL')
            db.executescript(SCHEMA)
            db.execute('PRAGMA user_version=316')
            now=ms(time.time())
            with db:
                db.execute("UPDATE session SET state='interrupted' WHERE state='running'")
                db.execute("INSERT OR IGNORE INTO setting VALUES('salt',?)",(secrets.token_bytes(32),))
                self.salt=db.execute("SELECT v FROM setting WHERE k='salt'").fetchone()[0]
                db.executemany("INSERT OR IGNORE INTO instrument(name) VALUES(?)",[(n,) for n in sorted(NAMES)])
                self.code={n:i for i,n in db.execute('SELECT n,name FROM instrument')}
                self.before=totals(db)
                self.sid=db.execute("INSERT INTO session VALUES(NULL,?,?,NULL,'running',?,?,?)",
                                    (now,now,int(with_http),period,'{}')).lastrowid
            self.stats=Counter()
            self.recent=OrderedDict()
            self.last_scan=None
            last=db.execute('SELECT ms FROM tape ORDER BY seq DESC LIMIT 1').fetchone()
            self.last_ms=last[0] if last else None
            self.note='等待数据。停止后已写入的记录会保留。'
            until=db.execute("SELECT v FROM setting WHERE k='retry_ms'").fetchone()
            self.cooldown=int(until[0]) if until else 0
        except Exception:
            db.close()
            raise

    def alias(self,group,raw):
        if type(raw) not in (str,int) or not str(raw):
            raise ValueError('identifier')
        return hashlib.blake2b((group+'|'+str(raw)).encode(),key=self.salt,digest_size=16).digest()

    def mark(self,t,kind,reason='',value=0):
        self.db.execute("INSERT INTO health VALUES(NULL,?,?,?,?,?)",(self.sid,t,kind,reason,value))

    def quote(self,t,v):
        name=v['name']
        if name not in NAMES or v['delivery'] not in DELIVERY:raise ValueError('unknown quote')
        item=self.alias('item',v['id'])
        n=self.code[name]
        k=v['kind']
        p=v['mills']
        w=v.get('wear')
        key=(item,n)
        if v.get('after_loss'):self.recent.clear()
        then=self.recent.pop(key,None)
        change=p-then if k=='update' and then is not None else None
        if k!='removed':
            self.recent[key]=p
            if len(self.recent)>120000:self.recent.popitem(last=False)
            self.stats['without_wear']+=int(w is None)
        if change is not None and change<0:self.stats['drops']+=1
        self.stats[k]+=1
        self.stats['saved']+=1
        self.last_ms=t
        return (self.sid,t,n,item,k,p,w,v['delivery'],v.get('paint'),change)

    def capture(self,k,data):
        start,end=ms(data['started']),ms(data['ended'])
        if start>end:raise ValueError('clock')
        names=self.code
        if k=='asks':
            rows=[[names[r['name']],self.alias('item',r['id']).hex(),r['mills'],
                   r['wear'],r.get('paint'),r.get('seed'),r.get('delivery','unknown')]
                  for r in data['rows']]
            coverage={str(names[n]):[d['seen'],d['accepted'],int(d['capped']),int(d['missing'])]
                      for n,d in data['coverage'].items()}
            payload={'rows':rows,'coverage':coverage}
            self.stats['capped_title_scans']+=sum(q[2] for q in coverage.values())
            self.stats['missing_title_scans']+=sum(q[3] for q in coverage.values())
            comparison=''
            current={(x[0],x[1]):x[2] for x in rows}
            if self.last_scan is not None:
                prev=self.last_scan
                adds=len(current.keys()-prev.keys())
                drops=sum(x in prev and current[x]<prev[x] for x in current)
                comparison=f'，较上次新见 {adds} 件、降价 {drops} 件'
                self.stats['ask_entries']+=adds
                self.stats['ask_drops']+=drops
            self.last_scan=current
            self.note=f'逐件复核 {len(rows)} 件'+comparison+'。新见只指进入可见样本。'
        else:
            rows=[[names[r['name']],self.alias('order',r['id']).hex(),r['mills'],
                   self.alias('buyer',r['buyer']).hex() if r.get('buyer') is not None else None,
                   r.get('remaining')]
                  for r in data['orders']]
            payload={'orders':rows,'truncated':{str(names[n]):int(flag) for n,flag in data['truncated'].items()}}
            if 'wax_window' in data:
                import waxwire
                payload['wax_window']=waxwire.seal(data['wax_window'],self.alias,self.code)
            if 'buyer_trace327' in data:
                import buyer327
                payload['buyer_trace327']=buyer327.checked(data['buyer_trace327'],rows)
            for field in ('book','known'):
                payload[field]={str(names[n]):[round(float(p)*1000) for p in vals]
                                for n,vals in data[field].items()}
            for d in (3,4,5):
                self.stats[f'depth{d}_title_scans']+=sum(len(v)>=d for v in payload['book'].values())
                self.stats[f'known{d}_title_scans']+=sum(len(v)>=d for v in payload['known'].values())
            n5=sum(len(v)>=5 for v in payload['known'].values())
            visible=sum(r[3] is not None for r in rows)
            self.note=f'买单 {len(rows)} 条，带买家代号 {visible} 条。至少 5 名可区分买家的产物档有 {n5} 个。'
        self.db.execute('INSERT INTO scan VALUES(NULL,?,?,?,?,?,?,?)',
                        (self.sid,start,end,k,data['calls'],len(rows),zlib.compress(compact(payload).encode(),3)))
        self.stats[k]+=1
        self.stats[k+'_rows']+=len(rows)

    def batch(self,events):
        # A failed transaction terminates the writer. Never retry the in-memory
        # counters after rollback. On restart, only committed counts are read.
        buffer=[]
        with self.db:
            for v in events:
                k=v['kind']
                stamp=ms(v['ts'])
                if k in PRICE_EVENTS:
                    buffer.append(self.quote(stamp,v))
                elif k=='traffic':
                    count,invalid=v['seen'],v['invalid']
                    self.stats['seen']+=count
                    self.stats['invalid']+=invalid
                    self.mark(stamp,'traffic','',count)
                    if invalid:self.mark(stamp,'invalid','',invalid)
                elif k in ('asks','bids'):
                    self.capture(k,v['data'])
                else:
                    if k in ('disconnected','subscribed','lost','clock_gap'):
                        self.recent.clear()
                    if k in ('http_error','clock_gap'):self.last_scan=None
                    if k=='lost':self.stats['lost']+=v['value']
                    if k in ('disconnected','http_error','clock_gap'):self.stats[k]+=1
                    if k=='cooldown':
                        self.db.execute("INSERT OR REPLACE INTO setting VALUES('retry_ms',?)",(v['value'],))
                    self.mark(stamp,k,v.get('reason',''),v.get('value',0))
            self.db.executemany('INSERT INTO tape VALUES(NULL,?,?,?,?,?,?,?,?,?,?)',buffer)
            self.db.execute('UPDATE session SET heartbeat_ms=?,counters=? WHERE sid=?',
                            (ms(time.time()),compact(self.stats),self.sid))

    def close(self,ok=True):
        try:
            with self.db:
                self.db.execute('UPDATE session SET state=?,end_ms=? WHERE sid=?',
                                ('stopped' if ok else 'failed',ms(time.time()),self.sid))
        finally:
            self.db.close()


def export(folder):
    """Read one consistent view. No account fields or raw payloads in export."""
    folder=Path(folder)
    if not (folder/DB).is_file():raise UserError('请先启动一次采集。')
    room(folder)
    out=folder/'Reports'
    out.mkdir(exist_ok=True)
    end=ms(time.time())
    start=end-86400000
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    result=out/f'check316_{stamp}.json'
    archive=out/f'research316_{stamp}.zip'
    tmp=result.with_suffix('.writing')
    zip_tmp=archive.with_suffix('.part')
    try:
        with closing(sqlite3.connect((folder/DB).resolve().as_uri()+'?mode=ro',uri=True,timeout=4)) as db:
            db.execute('BEGIN')
            if db.execute('PRAGMA user_version').fetchone()[0]!=316:
                raise UserError('数据文件还没有就绪。')
            summary=dict(format='PYCSON-316-summary-v1',source='Waxpeer',unit='USD/1000',
                         until_ms=end,from_ms=start,total=dict(totals(db)),
                         sessions=db.execute('SELECT COUNT(*) FROM session').fetchone()[0],
                         interrupted=db.execute("SELECT COUNT(*) FROM session WHERE state='interrupted'").fetchone()[0])
            where=' WHERE ms BETWEEN ? AND ?'
            span=(start,end)
            summary['last_24h']={
                'events':dict(db.execute('SELECT kind,count(*) FROM tape'+where+' GROUP BY kind',span)),
                'scans':dict(db.execute('SELECT kind,count(*) FROM scan WHERE end_ms BETWEEN ? AND ? GROUP BY kind',span)),
                'errors':list(db.execute("SELECT kind,reason,count(*) FROM health"+where+
                                      " AND kind IN ('http_error','disconnected','lost','clock_gap') GROUP BY kind,reason",span)),
                'seen_invalid_lost':dict(db.execute('SELECT kind,sum(value) FROM health'+where+
                                        " AND kind IN ('traffic','invalid','lost') GROUP BY kind",span)),
                'range_ms':db.execute('SELECT min(ms),max(ms) FROM tape'+where,span).fetchone()}
            unique,changes=db.execute(
                'SELECT count(distinct item),count(case when change_mills<0 then 1 end) FROM tape'+where,
                span).fetchone()
            summary['last_24h'].update(unique_listings=unique,price_decreases=changes)
            import buyer327
            summary['last_24h']['buyer327']=buyer327.audit(db,start,end)
            depth=summary['last_24h']['depth_by_title']={}
            columns={'events':'seq sid ms n item kind mills wear delivery paint change_mills',
                     'scans':'seq sid start_ms end_ms kind calls size data',
                     'health':'seq sid ms kind reason value',
                     'sessions':'sid start_ms heartbeat_ms end_ms state with_http period_s'}
            meta=dict(summary=summary,columns=columns,names=dict(db.execute('SELECT n,name FROM instrument')),
                      asks='n item mills wear paint seed delivery',coverage='seen accepted capped missing',
                      orders='n order mills buyer remaining',units='UTC epoch ms, USD thousandths. No trade data.')
            queries={'events':'SELECT seq,sid,ms,n,lower(hex(item)),kind,mills,wear,delivery,paint,change_mills FROM tape'+where,
                     'scans':'SELECT * FROM scan WHERE end_ms BETWEEN ? AND ?',
                     'health':'SELECT * FROM health'+where,
                     'sessions':'SELECT sid,start_ms,heartbeat_ms,end_ms,state,with_http,period_s FROM session WHERE coalesce(end_ms,heartbeat_ms)>=? AND start_ms<=?'}
            with ZipFile(zip_tmp,'w',compression=ZIP_DEFLATED,compresslevel=4) as z:
                for key,sql in queries.items():
                    with z.open(key+'.jsonl','w',force_zip64=True) as sink:
                        for i,row in enumerate(db.execute(sql+' ORDER BY 1',span)):
                            if i%10000==0:room(folder)
                            if key=='scans':
                                data=json.loads(zlib.decompress(row[-1]))
                                if row[4]=='bids':
                                    data.pop('wax_window',None)  # extra stable aliases stay local
                                    for code,book in data['book'].items():
                                        name=meta['names'][int(code)]
                                        d=depth.setdefault(name,Counter(samples=0,orders3=0,orders4=0,buyers3=0,buyers4=0))
                                        d['samples']+=1
                                        for k in (3,4):
                                            d['orders'+str(k)]+=int(len(book)>=k)
                                            d['buyers'+str(k)]+=int(len(data['known'][code])>=k)
                                row=(*row[:-1],data)
                            sink.write((compact(row)+'\n').encode())
                z.writestr('manifest.json',compact(meta))
            tmp.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
            zip_tmp.replace(archive)
            tmp.replace(result)
        return result
    finally:
        zip_tmp.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)
