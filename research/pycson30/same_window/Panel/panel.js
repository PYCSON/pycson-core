'use strict';
const byId=id=>document.getElementById(id);
const say=x=>{byId('msg').textContent=x};
const network=chrome.devtools.network,inspected=chrome.devtools.inspectedWindow;
const goods=BuffAudit.sets[0];
const hex=b=>Array.from(new Uint8Array(b),x=>x.toString(16).padStart(2,'0')).join('');
const sleep=n=>new Promise(r=>setTimeout(r,n));
let stopped=false,base='',token='',originTab='',expected=0,deadline=0,session=null,abort=null;
const read=expr=>new Promise((resolve,reject)=>inspected.eval(expr,(value,ex)=>ex?reject(Error('context')):resolve(value)));
function check(){if(stopped)throw Error('stop');if(deadline&&Date.now()>deadline)throw Error('time')}
async function local(op,payload,ms){
  check();
  const ac=new AbortController();abort=ac;
  const timer=setTimeout(()=>ac.abort(),ms);
  try{
    const res=await fetch(base+'/'+op,{method:'POST',mode:'cors',cache:'no-store',redirect:'error',
      referrerPolicy:'no-referrer',credentials:'omit',headers:{'Content-Type':'application/json','X-Pycson':token},
      body:JSON.stringify(payload),signal:ac.signal});
    if(!res.ok)throw Error('link');
    const d=await res.json();check();
    if(!d.ok)throw Error('local');
    return d;
  }finally{clearTimeout(timer);abort=null}
}
const at=g=>'https://buff.163.com/goods/'+g;
function place(){
  return read("location.origin+location.pathname");
}
function disconnect(){
  network.onNavigated.removeListener(nav);
  network.onRequestFinished.removeListener(receive);
}
function halt(reason){
  if(stopped)return;
  stopped=true;disconnect();abort?.abort();session?.reject(Error('stop'));
  byId('stop').disabled=true;
  say(reason);
}
byId('stop').onclick=()=>halt('本轮已停止。');
function nav(s){
  if(!expected||stopped)return;
  try{
    const u=new URL(s);
    if(u.origin+u.pathname!==at(expected))halt('商品页跳转。已停止，不再打开后续页面。');
  }catch{halt('页面变化，已停止。')}
}
function receive(entry){
  const live=session;
  if(stopped||!live)return;
  const g=BuffAudit.scope(entry);
  if(!g)return;
  if(live.captured)return halt('同一页收到重复响应，未合并。');
  if(g!==expected)return halt('商品不一致，已停止。');
  live.captured=true;
  try {
    const stamp=BuffAudit.clock(entry,Date.now(),live.from);
    if(stamp[1]>deadline)throw Error('time');
    entry.getContent(async(raw,encoding)=>{
      if(stopped||live!==session)return;
      try{
        check();
        if(encoding)throw Error('encoding');
        const page=await BuffAudit.parse(raw,g,stamp,live.alias);
        check();
        page.paired=await PairProof.bind(raw,live.alias,stamp,true,true);
        live.profiles.add(raw);
        live.resolve(page);
      }catch{live.reject(Error('body'))}
    });
  }catch{live.reject(Error('response'))}
}
function toGood(g){
  return new Promise((resolve,reject)=>{
    chrome.runtime.sendMessage({task:'one-nav',tabId:inspected.tabId,goods:g},ok=>{
      if(chrome.runtime.lastError||ok!==true)reject(Error('nav'));else resolve();
    });
  });
}
async function collect(g,previous,alias,profiles){
  check();
  if(await place()!==previous)throw Error('context');
  check();expected=g;
  const from=Date.now();
  let timer;
  try{
    const page=await new Promise((resolve,reject)=>{
      session={from,resolve,reject,profiles,alias,captured:false};
      timer=setTimeout(()=>reject(Error('wait')),Math.min(10000,deadline-from));
      toGood(g).catch(reject);
    });
    check();
    if(await place()!==at(g))throw Error('context');
    let q={status:'not_read'};
    // Read-only visible quantities and optional order keys. Never click supply.
    const expr='('+Evidence.rendered.toString()+')('+g+','+JSON.stringify([from,page.stamp[0],page.stamp[1]])+')';
    for(let k=0;k<5;k++){
      await sleep(145);check();
      let dom;
      try{dom=await read(expr)}catch{throw Error('context')}
      if(dom?.blocked)throw Error('blocked');
      q=await PairProof.reconcile(page,dom,alias);
      if(q.status==='price_multiset'||page.screen)break;
    }
    check();
    return [page,q];
  }finally{clearTimeout(timer);session=null}
}
async function run(follow=false){
  if(byId('chain'))byId('chain').disabled=true;
  byId('go').disabled=true;byId('stop').disabled=false;
  const url=await read("location.hostname==='127.0.0.1'&&location.pathname==='/pycson-one/'?location.href:''");
  const parts=/^(http:\/\/127\.0\.0\.1:[1-9]\d{3,4})\/pycson-one\/#([a-f0-9]{48})$/.exec(url);
  if(!parts||typeof chrome.runtime?.sendMessage!=='function'){
    say('请从 Run.cmd 打开的本机页使用支持此面板的浏览器。');byId('go').disabled=false;if(byId('chain'))byId('chain').disabled=false;return;
  }
  base=parts[1];originTab=base+'/pycson-one/';token=parts[2];
  say('等待新挂牌与材料预筛，连续核对先等齐十件报价。请保留本窗口。');
  const gate=await local('arm',follow?{follow:true,prefix:true}:{},follow?205000:180000);
  if(gate.skip)return halt('这轮底料不足或数据不连续。未打开商品页，结果见本地程序。');
  let start=gate.end;
  if(!Number.isSafeInteger(start)||Date.now()<start)throw Error('clock');
  deadline=start+30000;
  if(follow){
    if(!Number.isSafeInteger(gate.released)||gate.released<start||Date.now()<gate.released||
       !Number.isSafeInteger(gate.until)||gate.until>deadline||gate.until<Date.now()+7960)throw Error('clock');
    deadline=gate.until;
  }else if(Date.now()-start>6500)throw Error('clock');
  const key=await crypto.subtle.generateKey({name:'HMAC',hash:'SHA-256'},false,['sign']);
  const alias=async(kind,value)=>hex(await crypto.subtle.sign('HMAC',key,new TextEncoder().encode(kind+'|'+value))).slice(0,32);
  network.onNavigated.addListener(nav);
  network.onRequestFinished.addListener(receive);
  let previous=originTab;
  async function pass(n){
    const profiles=Evidence.profiles(),pages=[],rendered=[];
    for(let i=0;i<goods.length;i++){
      // Do not begin another page when even our mandatory waits cannot fit.
      const sleeps=(4-i)*145+(3-i)*800+(n===1?4980:0);
      if(follow && Date.now()+sleeps>deadline)throw Error('time');
      say((n===1?'首读':n===2?'复核原单':n+' 核对同期买单')+' '+(i+1)+' / 4。出现登录或访问限制请停止。');
      const [p,q]=await collect(goods[i],previous,alias,profiles);
      previous=at(goods[i]);pages.push(p);rendered.push(q);
      if(i!==goods.length-1){
        if(follow&&n===1&&gate.preview===true){
          // Reuse the mandatory page gap. This call only goes to local loopback.
          const [z]=await Promise.all([local('first',{preview:p},3000),sleep(800)]);
          if(z.skip)return null;
        }else await sleep(800);
      }
    }
    check();
    const record={format:'pycson.buff.passive.1',reason:'complete',start,stop:Date.now(),pages,execution_verified:false};
    return {record,profiles:profiles.summary(),rendered};
  }
  const first=await pass(1);
  if(!first)return halt('已读求购页不足以支持本轮条件，提前停止。详见本机报告。');
  say('本机检查首读账号、显示数量和相容磨损。');
  const next=await local('first',first,6000);
  if(!next.again)return halt('首读证据或剩余时间不足，不再访问市场。详见本机报告。');
  if(!Number.isSafeInteger(next.after)||next.after<first.record.stop+2000||next.after>=deadline)throw Error('clock');
  say('首读已固定。将再看一次原四页，同一轮不重复计数。');
  while(Date.now()<next.after){check();await sleep(Math.min(500,next.after-Date.now()))}
  check();
  const second=await pass(2);
  disconnect();check();deadline=0;
  say('已收到两次观察，正在本机核对同一批买单与挂牌。');
  const result=await local('finish',second,195000);
  if(follow){
    let step=result;
    for(const round of ['C','D']){
      if(step.more!==true)break;
      say('等待 '+round+' 紧邻新挂牌，原十件缺失即停止。');
      const gate=await local('next',{},92000);
      if(gate.more!==true){step=gate;break}
      const end=gate.end;
      if(gate.label!==round||!Number.isSafeInteger(end)||end<=start||
          Date.now()<end||Date.now()-end>5500)throw Error('clock');
      check();
      // The tab must still be the last normal product page, with no login prompt.
      if(await place()!==previous)throw Error('context');
      const state=await read('('+Evidence.rendered.toString()+')('+goods[3]+')');
      if(!state||state.blocked||!Array.isArray(state.values))throw Error('context');
      check();start=end;deadline=end+30000;
      network.onNavigated.addListener(nav);
      network.onRequestFinished.addListener(receive);
      const body=await pass(round);
      disconnect();check();deadline=0;
      say('核对 '+round+' 原十件及新读到的买单。');
      step=await local('observe',body,92000);
    }
    return halt(step.reason==='D_observed'?'已观察至 D。仅供压力分析，未确认交付或盈利。':'本轮已停止，未补配。详见本机报告。');
  }
  halt(result.matched?'完成一组同窗时间核对，未确认成交。':'未通过同窗检查。详见本机报告。');
}
byId('go').onclick=()=>run().catch(()=>halt('已停止。未收齐、超时、页面受限或本机核验不通过。请看本机状态，不连续重试。'));
if(byId('chain'))byId('chain').onclick=()=>run(true).catch(()=>halt('核对已停止，未沿用旧报价。请看本机状态。'));
