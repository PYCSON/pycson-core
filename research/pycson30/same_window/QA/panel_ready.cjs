'use strict';
// Offline execution of the actual panel. No browser, socket or HTTP transport.
// Only synthetic order bodies and virtual DevTools events. StdIO talks to
// ready_writer.py, which calls the real loopback handler in a private test.
const path=require('node:path'),vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const audit=global.BuffAudit=require('../Panel/audit.js');
const evidence=require('../Panel/observe.js');
const T=1800000000000;
const rows=JSON.parse(execFileSync(process.execPath,[path.join(__dirname,'supply_source.js'),
   ['event','eventWide'].includes(process.argv[2])?'delta_life_event_later_event_nine':'delta_life_event_future','',JSON.stringify([3460,10440,3500,3500].map(x=>[x,1445,1445,1445])),'wire',process.argv[2]]));
const input=require('node:readline').createInterface({input:process.stdin})[Symbol.asyncIterator]();
const url='http://127.0.0.1:12345/pycson-one/#'+'a'.repeat(48);
let location=url.split('#')[0],clock=T-29000,count=0,dom=null;
const request={addListener(f){this.receive=f},removeListener(){this.receive=null}};
const nav={addListener(f){this.check=f},removeListener(){this.check=null}};
const ui={msg:{},chain:{},stop:{},go:{}};
const env={
  document:{getElementById:q=>ui[q]},crypto:require('node:crypto').webcrypto,TextEncoder,URL,AbortController,
  Date:{now:()=>clock},clearTimeout(){},setTimeout(f,n){
    if(n<=800){clock+=n;queueMicrotask(f)} // Advance only sleeps, not rejection timers.
  },
  BuffAudit:audit,Evidence:evidence,PairProof:evidence.pair,
  fetch:async (dst,opts)=>{
    assert(dst.startsWith('http://127.0.0.1:12345/'));
    const op=new URL(dst).pathname;
    console.log(JSON.stringify({op,clock,pages:count,body:JSON.parse(opts.body)}));
    const {value}=await input.next();
    const d=JSON.parse(value);
    if(JSON.parse(opts.body).preview)assert.equal(clock,d.clock+800);
    else{assert(d.clock>=clock);clock=d.clock;}
    return {ok:true,json:async()=>d.result};
  },
  chrome:{devtools:{network:{onRequestFinished:request,onNavigated:nav},
    inspectedWindow:{tabId:1,eval(expr,cb){
      cb(expr.includes('location.hostname===')?url:expr==='location.origin+location.pathname'?location:dom);
    }}},
    runtime:{sendMessage(m,reply){
      assert.equal(m.task,'one-nav');
      assert.equal(m.goods,audit.sets[0][count%4]);
      assert(count<16);
      const entry=rows[count++];dom=entry.dom;
      location='https://buff.163.com/goods/'+m.goods;nav.check(location);reply(true);
      // One offline comparison changes only initial navigation time.
      if(count===1&&process.argv[2]==='eventWide')clock+=3000;
      // B already contains the cut. Align the virtual server's first response with its fixture.
      if(count===1&&process.argv[2]==='cut_snapshot')clock+=2800;
      if(process.argv[2].startsWith('gap8_slow')&&(count-1)%4)clock+=555;
      clock+=400;const begun=clock;clock+=100;
      request.receive({request:{method:'GET',url:'https://buff.163.com/api/market/goods/buy_order?game=csgo&goods_id='+m.goods},
        response:{status:200,content:{mimeType:'application/json'},headers:[{name:'Date',value:new Date(begun).toUTCString()}]},
        time:100,startedDateTime:new Date(begun).toISOString(),getContent(cb){cb(entry.raw,'')}});
    }}
  }
};
vm.createContext(env);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../Panel/panel.js'),'utf8'),env);
const action=process.argv[2].startsWith('source8') ? ui.go.onclick() :
  process.argv[2]==='chain8' ? ui.chain.onclick() : vm.runInContext('run(true)',env);
action.then(()=>{
   console.log(JSON.stringify({op:'done',pages:count,clock,text:ui.msg.textContent}));process.exit(0);
},e=>{console.error(e.message);process.exit(1)});
