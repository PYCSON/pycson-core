"""Exercise the desktop's real HTTP parser with in-memory HTTP/1.1 frames."""
import http.client
import io,json,sys,unittest
from urllib.parse import urlsplit,parse_qs
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path.cwd()/'QA'))
from grouped_offline import simulate


class Transport:
    def __init__(self,setup,read,close):
        self.setup,self.read,self.close=setup,read,close
        self.opens=self.closed=self.requests=0
        self.times=[]

    def __call__(self,st,clock,response):
        trace=self
        class Stream:
            def __init__(self):
                self.buf=b''
                self.down=False
                self.group=1700000120<=clock.now<1700000180
                if self.group:
                    trace.opens+=1
                    clock.now+=trace.setup/1000
            def close(self):
                if not self.down and self.group:trace.closed+=1
                self.down=True
            def sendall(self,chunk):
                assert not self.down
                self.buf+=chunk
            def makefile(self,*args):
                line,payload=self.buf.split(b'\r\n\r\n',1)
                self.buf=b''
                method,url,_=line.split(b'\r\n')[0].decode('ascii').split()
                parsed=urlsplit(url)
                qs=parse_qs(parsed.query)
                assert qs.pop('api')==['offline-fixture']
                if self.group:
                    trace.requests+=1
                    trace.times.append(round((clock.now-1700000120)*1000))
                    clock.now+=trace.read/1000
                if method=='POST':
                    assert parsed.path=='/v1/check-availability'
                    data=dict(items=response(None,None,json.loads(payload)['item_ids'],None))
                else:
                    assert method=='GET' and parsed.path=='/v2/buy-orders'
                    data=dict(orders=response(None,dict(name=qs['name'],skip=int(qs['skip'][0]),
                              own='own' in qs),None,None))
                body=json.dumps(dict(success=True,**data)).encode()
                header='HTTP/1.1 200 OK\r\nContent-Length: %d\r\n'%len(body)
                if trace.close:header+='Connection: close\r\n'
                return io.BytesIO((header+'\r\n').encode()+body)
        class Local(http.client.HTTPSConnection):
            def connect(self):
                assert self.host=='api.waxpeer.com' and self.port==443
                self.sock=Stream()
        st.enter_context(patch.object(http.client.HTTPSConnection,'connect',Local.connect))


def run(case='crowded',setup=200,read=100,close=False):
    t=Transport(setup,read,close)
    r=simulate(case,t)
    assert t.closed==t.opens
    assert all(y-x>=4000+read for x,y in zip(t.times,t.times[1:]))
    return dict(setup_ms=setup,read_ms=read,close=close,requests=t.requests,connections=t.opens,
                link=t.link,elapsed_ms=r['elapsed'],mid=r['mid'],orders=r['orders'],
                status=r['status'],pressure=r['pressure'])


def compare():
    return dict(latency_fixture=run(),server_closes=run(close=True),slow=run(read=225),
                missing=run('missing'),self_changed=run('own'),replaced=run('replace'),
                anonymous=run('blank'),repeated=run('repeat'),condition=run('condition'))


class TestLink(unittest.TestCase):
    def test_link(self):
        results=compare()
        for k,r in results.items():
            with self.subTest(k=k):
                self.assertEqual(r['pressure'],k=='latency_fixture')
                self.assertEqual(r['connections'],8 if k=='server_closes' else 2)
                self.assertEqual(r['requests'],4 if k in ('anonymous','repeated','condition') else 8)
                self.assertEqual(r['link']['requests'],r['requests']-1)
        a=results['latency_fixture']
        self.assertEqual(a['orders'],[5]*4)
        self.assertEqual(a['mid'],8)
        self.assertLessEqual(abs(a['elapsed_ms']-29200),1)
        self.assertEqual(a['link']['reused'],6)
        self.assertEqual(results['missing']['status'],'mid_base_short')
        self.assertEqual(results['self_changed']['status'],'self_changed')
        self.assertEqual(results['replaced']['status'],'terms_short')
        for k in ('server_closes','slow'):
            self.assertEqual(results[k]['status'],'clock_or_cache')


if __name__=='__main__':
    if sys.argv[1:]==['--compare']:print(json.dumps(compare(),indent=2))
    else:unittest.main()
