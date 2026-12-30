"""Foreground loopback handoff. No external connection, raw order persistence or installer."""
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
import json,os,re,secrets,sys,time,webbrowser
import cue,engine,paired,follow,ready,verify as v

HOME=b"""<!doctype html><meta charset=utf-8><title>PYCSON</title><h2>PYCSON</h2>"""
NOTE='按 F12，打开「PYCSON 原十件」，点「一次核对 B、C、D」或「只看 B」。只在获准正常查看 BUFF 求购时使用。单窗至多 8 页，连续核对至多 16 页。保留此标签和开发者工具。本次结束后自动停止。'
class Local(HTTPServer):
    allow_reuse_address=False
    def __init__(self,one):
        super().__init__(('127.0.0.1',0),Handler)
        self.host='127.0.0.1:'+str(self.server_port)
        self.token=secrets.token_hex(24)
        self.one=one;self.owner=None;self.done=False;self.timeout=.3
    def handle_error(self,*args):pass
    def get_request(self):
        conn,addr=super().get_request();conn.settimeout(2);return conn,addr

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def send(self,status,data=b'',origin=None):
        self.send_response(status)
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header('Content-Type',('text/html' if self.command=='GET' else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        if origin:
            self.send_header('Access-Control-Allow-Origin',origin)
            self.send_header('Access-Control-Allow-Methods','POST')
            self.send_header('Access-Control-Allow-Headers','Content-Type, X-Pycson')
        self.end_headers()
        if data:self.wfile.write(data)
    def origin(self):
        origin=self.headers.get('Origin','')
        if (self.headers.get('Host')==self.server.host and self.path in ('/arm','/first','/finish','/next','/observe') and
            re.fullmatch(r'chrome-extension://[a-p]{32}',origin) and self.server.owner in (None,origin)):
            return origin
    def do_GET(self):
        if self.path!='/pycson-one/' or self.headers.get('Host')!=self.server.host:return self.send(404)
        self.send(200,HOME+NOTE.encode())
    def do_OPTIONS(self):
        origin=self.origin()
        if not origin:return self.send(403)
        self.send(204,origin=origin)
    def do_POST(self):
        s=self.server;origin=self.origin()
        if (not origin or s.done or self.headers.get('Content-Type')!='application/json'
            or not secrets.compare_digest(self.headers.get('X-Pycson','').encode(),s.token.encode())):return self.send(403)
        if self.path!=({'idle':'/arm','armed':'/first' if isinstance(s.one,paired.Pair) else '/finish','pinned':'/finish','waiting_next':'/next','waiting_read':'/observe'}.get(s.one.state)):return self.send(409)
        length=self.headers.get('Content-Length','')
        if not re.fullmatch('[0-9]{1,7}',length) or not 1<=int(length)<=900000:return self.send(413)
        s.owner=origin
        try:
            raw=self.rfile.read(int(length));v.check(len(raw)==int(length))
            body=json.loads(raw,object_pairs_hook=v.uniq)
            if self.path=='/arm':
                if isinstance(s.one,ready.Gated) and body=={'follow':True,'prefix':True} and all(x is True for x in body.values()):
                    s.one.follow=True
                    s.one.extended=True
                elif isinstance(s.one,follow.Series) and body=={'follow':True} and body['follow'] is True:
                    s.one.follow=True
                else:v.check(body=={})
                result=s.one.arm()
            elif self.path=='/next':
                v.check(body=={})
                result=s.one.next_window()
            elif self.path=='/observe':result=s.one.observe(body)
            elif self.path=='/first':
                if hasattr(s.one,'preview_pages') and set(body)=={'preview'}:
                    import prefixbound
                    result=prefixbound.preview(s.one,body['preview'])
                else:
                    seen=getattr(s.one,'preview_pages',[])
                    if seen:v.check(len(seen)==3 and body['record']['pages'][:3]==seen)
                    result=s.one.first(body)
            else:result=s.one.finish(body)
            s.done=s.one.state in ('skipped','finished')
            self.send(200,json.dumps(result).encode(),origin)
        except Exception as err:
            s.done=True
            print(str(err) if isinstance(err,cue.Stop) else '未通过数据、时钟或本机文件检查。停止本轮。',flush=True)
            self.send(400,b'{}',origin)
def locations(args):
    root=Path(__file__).resolve().parent
    if args==['--repeat8-319']:
        return v.DB.parent.parent/'Market319'/v.DB.name,root/'Reports319'
    return v.DB,root/'Reports'


def finalize(one):
    # A queued B-only report can coexist with the original ten-item pool.
    # Never overwrite that evidence with a generic interrupted-chain report.
    if one.pending is not None:
        one.end('interrupted_or_invalid')
    elif one.output is None and one.waiting_source is None and hasattr(one,'pool'):
        one.abort_b('incomplete_b')
    one.flush_source()


def main():
    path,out=locations(sys.argv[1:])
    sid=None
    if sys.argv[1:]==['--live8']:
        from live8 import Observed,locate
        from repeat8 import present
        path,sid=locate(v.DB,cue.millis())
        out=out.parent/('ReportsLive'+path.parent.name[-3:])
        print('已接入',path.parent.name,'。选「一次核对 B、C、D」先固定八件，补料未齐时仅查 B。',flush=True)
    elif sys.argv[1:] in (['--repeat8'],['--repeat8-319']):
        from repeat8 import Observed,present
        print('只看 B 时，未选出十件时，若至少八件底料和四页各五组过筛且时间足够，可复读原四页。总计最多八页。',flush=True)
    else:
        from source8 import Observed,present
    one=Observed(path,out)
    if sid is not None:one.writer_sid=sid
    with cue.read(path) as db:cue.arm(db,cue.millis())
    with Local(one) as s:
        url='http://'+s.host+'/pycson-one/#'+s.token
        print(NOTE,flush=True)
        if os.name=='nt':os.startfile('microsoft-edge:'+url)
        else:webbrowser.open(url)
        end=time.monotonic()+510
        try:
            while not s.done and time.monotonic()<end:
                s.handle_request()
                if one.state in ('armed','pinned') and cue.millis()>one.pin.end+37000:break
                if one.state in ('waiting_next','waiting_read'):
                    limit=88000 if one.state=='waiting_next' else 37000
                    if cue.millis()>one.pins[-1].end+limit:break
        finally:
            finalize(one)
    if one.output:
        data=json.loads(one.output.read_text(encoding="utf8"))
        import gap8
        print(follow.present(data),present(data),gap8.present(data))
        print('脱敏报告',one.output.name)
        try:
            import ReviewReports
            print(ReviewReports.message(ReviewReports.update(one.out)))
        except Exception:
            print('本地索引未更新，原报告已保存。')
        if os.name=='nt':os.startfile(str(one.out))
    else:print('未收到完整的有效观测。没有改用其他窗口。')
if __name__=='__main__':
    try:main()
    except cue.Stop as exc:print(str(exc))
    except KeyboardInterrupt:print('本轮已停止。')
    except Exception:print('本机启动失败，请确认原采集和目录权限。')
