"""A single foreground cue per user start. No browser access or network transport."""
from contextlib import contextmanager,closing
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
import hashlib,json,sqlite3,time
import join as j
import exposure as e

class Stop(Exception): pass

@dataclass(frozen=True)
class Pin:
    seq:int
    sid:int
    end:int
    key:bytes

def millis():return time.time_ns()//1_000_000

@contextmanager
def read(path):
    if not path.is_file():raise Stop('未找到 316 库，请在采集电脑的原 Windows 账号下使用。')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.4)) as db:
        db.execute('pragma query_only=ON')
        db.execute('pragma trusted_schema=OFF')
        db.execute('begin')
        if db.execute('pragma user_version').fetchone()!=(316,):raise Stop('库版本不匹配。')
        yield db

def arm(db,now):
    session=db.execute('select sid,heartbeat_ms,state,with_http from session order by sid desc limit 1').fetchone()
    if not session or session[2]!='running' or not 0<=now-session[1]<=12000:
        raise Stop('没有检测到采集心跳，请先确认原程序仍在运行。')
    if not session[3]:raise Stop('当前只有动态流，缺少挂牌快照。')
    seq=db.execute('select coalesce(max(seq),0) from scan').fetchone()[0]
    return seq,session[0],now

def material_hash(db,seq):
    frames=db.execute('select seq,sid,start_ms,end_ms,kind,size,packed from scan where seq between ? and ? order by seq',(seq-2,seq)).fetchall()
    if len(frames)!=3:raise Stop('缺前一轮材料扫描，不能核对留存。')
    h=hashlib.sha256()
    for i,(n,s,a,t,k,sz,z) in enumerate(frames):
        if (n!=seq-2+i or s!=frames[-1][1] or a>t or k!=('asks','bids','asks')[i]
            or (i and frames[i-1][3]>a) or (i!=1 and sz==0)):
            raise Stop('快照不连续或没有材料，暂不采四页。')
        h.update(json.dumps([n,s,a,t,k,sz]).encode())
        h.update(hashlib.sha256(z).digest())
    return frames,h.digest()

def next_pin(db,anchor,now):
    watermark,sid,armed=anchor
    if now<armed or now-armed>85000:raise Stop('未及时遇到新挂牌，请停止这轮面板。')
    fresh=db.execute("select seq,sid,end_ms from scan where seq>? and kind='asks' order by seq limit 2",(watermark,)).fetchall()
    if not fresh:return None
    seq,session,end=fresh[0]
    if session!=sid or len(fresh)!=1:raise Stop('采集已重启或错过了首个新扫描。')
    if end<armed or not 0<=now-end<=5000:raise Stop('新挂牌入库过晚，停止本轮。')
    frames,tag=material_hash(db,seq)
    start=frames[0][2]
    if end-start>150000:raise Stop('前后扫描间隔过长。')
    times=[start]
    for t,k,v in db.execute('select ms,kind,value from health where sid=? and ms between ? and ? order by ms',(sid,start,end)):
        if k in j.BAD:raise Stop('采集有中断，本轮不发提示。')
        if k=='traffic':
            if not v:raise Stop('采集流量中断。')
            times.append(t)
    times.append(end)
    if len(times)<3 or max(b-a for a,b in pairwise(times))>8000:raise Stop('采集动态有缺口。')
    for r in frames:j.read_frame(r[4],r[5],r[6])
    return Pin(seq,session,end,tag)

def remaining(pin,now):
    return max(0,min(30000,pin.end+30000-now))

def validate(view,pin):
    if not pin.end<=view['start_ms']<=view['last_ms']<=pin.end+30000:
        raise Stop('这份文件不在提示的 30 秒内。请确认导出时间。')

def finish(db,pin,view,now):
    validate(view,pin)
    frames,key=material_hash(db,pin.seq)
    if key!=pin.key or frames[-1][1]!=pin.sid or frames[-1][3]!=pin.end:
        raise Stop('原材料窗口发生变化，拒绝改配。')
    last=view['last_ms']
    if now<last-300:raise Stop('电脑时间与导出不一致。')
    bid=db.execute('select sid,kind,end_ms from scan where seq=?',(pin.seq+1,)).fetchone()
    if bid and bid[:2]!=(pin.sid,'bids'):raise Stop('原轮买单记录缺失，不能跨轮补配。')
    # A just-downloaded file often precedes the collector's own bids commit.
    heartbeat=db.execute('select heartbeat_ms from session where sid=?',(pin.sid,)).fetchone()
    if not bid or not heartbeat or heartbeat[0]<max(last,bid[2])+1000:
        if now-pin.end>185000:raise Stop('采集快照未完整写入，停止核对。')
        return None
    res=j.link(db,view)
    if res.get('status')=='AB_clock_only':
        if res['ms_last_after_B']!=last-pin.end:raise Stop('实际匹配的扫描与提示不一致。')
    return dict(format='pycson.same_window.2',exit_observation=view,
        material_check=res,ms_first_after_signal_scan=view['start_ms']-pin.end,
        ms_last_after_signal_scan=last-pin.end,confirmed_furnaces=0,ev_usd=None,execution_verified=False)

def load_file(path,pin):
    view=e.study(path)
    validate(view,pin)
    return view

def clock_ok(wall0,mono0,wall,mono):
    if abs((wall-wall0)-(mono-mono0)*1000)>1500 or wall<wall0 or mono<mono0:
        raise Stop('时钟跳变，请勿使用本轮。')
