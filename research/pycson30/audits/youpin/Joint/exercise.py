"""Offline Python/JS integration with simulated Playwright events. No external traffic."""
import asyncio
import json
from email.utils import formatdate
from types import SimpleNamespace
from collections import Counter
from offline import wax, offer, check_safety
from observe import WAX, UU, PC, HERE, once, now


class Page:
    def __init__(self,ctx):
        self.ctx=ctx
        self.url=''
        self.main_frame=self
        self.callback=None

    async def close(self):
        pass

    def on(self,key,cb):
        assert key=='request'
        self.callback=cb

    def expect_response(self,f,timeout):
        self.match=f
        self.value=asyncio.get_running_loop().create_future()
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self,*args):
        pass

    async def count(self):
        return 0

    def locator(self,selector):
        return self

    async def reload(self,**kwargs):
        return await self.goto(self.url,**kwargs)

    async def goto(self,url,wait_until):
        assert wait_until=='domcontentloaded'
        self.url=url
        self.ctx.cnt[url]+=1
        j=self.ctx.cnt[url]
        self.origin=now()
        case=self.ctx.case
        self.data={}
        self.html=''
        if url in WAX:
            change=case if (j==2 and case!='delay') or (j==3 and case=='delay') else ''
            self.html=wax(WAX.index(url),change)
        else:
            i=UU.index(url)
            if j==2:
                await asyncio.sleep(1.02)
            html,b=offer(i,case)
            self.content=json.dumps(b).encode()
            self.data=dict(rows=b['data']['purchaseOrderResponseList'],title=html.split('<tr><td>')[-1].split('</td>')[0])
            self.request=SimpleNamespace(url=PC,method='POST',frame=self,redirected_from=None,
                timing=dict(startTime=now(),responseEnd=0),
                post_data=json.dumps(dict(templateId=int(url.split('=')[-1]),pageIndex=1,pageSize=30)))
            self.status=200
            self.from_service_worker=False
            self.headers={'content-type':'application/json'}
            self.callback(self.request)
            # The Page double uses a separate response object with the target URL.
            r=SimpleNamespace(url=PC,request=self.request,status=200,from_service_worker=False,
                              body=self.body,finished=self.close,headers_array=self.headers_array,headers=self.headers)
            assert self.match(r)
            self.value.set_result(r)
        return SimpleNamespace(status=200,url=url)

    async def headers_array(self):
        return [dict(name='date',value=formatdate(usegmt=True)),dict(name='age',value='5' if self.ctx.case=='stale' else '0')]

    async def body(self):
        return self.content

    async def wait_for_function(self,code,arg,**kw):
        data=await self.ctx.send(op='table',code=code,arg=dict(self.data,i=arg),
                                  html=self.html,url=self.url,origin=self.origin)
        async def read():
            return data
        return SimpleNamespace(json_value=read)


class Mock:
    def __init__(self,case):
        self.case=case
        self.lock=asyncio.Lock()
        self.cnt=Counter()

    async def send(self,**kw):
        async with self.lock:
            self.proc.stdin.write(json.dumps(kw).encode()+b'\n')
            return json.loads(await self.proc.stdout.readline())

    async def new_context(self,offline):
        assert offline
        self.proc=await asyncio.create_subprocess_exec('node',str(HERE/'fixture.cjs'),
            stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE)
        return SimpleNamespace(new_page=self.local,close=self.close)

    async def local(self):
        return SimpleNamespace(add_script_tag=lambda content:self.send(op='script',code=content),
                               evaluate=lambda code,arg:self.send(op='evaluate',code=code,arg=arg))

    async def new_page(self):
        return Page(self)

    async def close(self):
        self.proc.stdin.close()
        await self.proc.wait()


async def run():
    print('SIMULATION ONLY',check_safety(),flush=True)
    for case,expect in [('ok','conditional_candidates'),('replace','originals_changed'),
                        ('reprice','originals_changed'),('delay','originals_changed'),
                        ('ties','ties_only'),('repeat','no_numeric_overlap'),
                        ('unreachable','no_numeric_overlap'),('anonymous','no_numeric_overlap'),
                        ('stale','unbound')]:
        ctx=Mock(case)
        z=await once(ctx,ctx)
        print(case,z['status'],z['checks'],sum(ctx.cnt.values()),flush=True)
        assert z['status']==expect, z
        assert sum(ctx.cnt.values())==dict(replace=8,reprice=8,stale=6).get(case,14)
        if case=='unreachable':
            assert z['four']['unique'] and not z['outer_unique']
        assert not z['verified_buyers'] and z['ev'] is None and not z['locked']
        assert all(k not in json.dumps(z) for k in ('PRIVATE','7000000000','880000000000','8400000'))
    print('PASS')


if __name__=='__main__':
    asyncio.run(run())
