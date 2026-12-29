'use strict';
// All requests, pages, clocks and browser callbacks in this test are synthetic.
// No ports, real market, browser storage or connection.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),vm=require('node:vm');
const src=n=>fs.readFileSync(path.join(__dirname,'..','Panel',n+'.js'),'utf8');
const proof=require('../Panel/observe.js');
const T=1800000000000,goods=[968397,968438,773774,773764];
const url='http://127.0.0.1:49361',secret='a'.repeat(48);
function event(){
  let listeners=new Set();
  return {addListener(f){listeners.add(f)},removeListener(f){listeners.delete(f)},
    fire(...args){for(const f of [...listeners])f(...args)},left(){return listeners.size}};
}
function payload(g,t){
  const user_infos={};
  const items=Array.from({length:5},(_,i)=>{
    const u='uid_private_'+i;
    user_infos[u]={user_id:'alias_private_'+i,nickname:'do-not-log'};
    return {price:(300-i)+'.00',id:'order_private_'+g+'_'+i,user_id:u,
      goods_id:g,appid:730,game:'csgo',num:1,real_num:0,frozen_num:0,
      created_at:Math.floor(T/1000)-60,fee:'0.00',pay_method:1,supported_pay_channels:['regular'],tradable_cooldown:null,allow_tradable_cooldown:0,expire_time:[T+86400000, String((T+8*86400000)/1000), null, null, T+9*86400000][i],state_text:'求购中',state:'active',specific:[]};
  });
  return JSON.stringify({code:'OK',data:{page_num:1,items,user_infos}});
}
function fixture(g,t,mode){
  return {request:{url:'https://buff.163.com/api/market/goods/buy_order?game=csgo&goods_id='+g+'&page_num=1',
    method:'GET'},startedDateTime:new Date(t).toISOString(),time:10,_fromCache:mode==='cache',
    response:{status:mode==='refuse'?403:200,bodySize:1010,content:{mimeType:'application/json'},
    headers:[{name:'Date',value:new Date(mode==='old'?t-10000:t).toUTCString()}]},
    getContent(cb){cb(mode==='login'?'{"code":"Login Required"}':payload(g,t),'')}};
}
async function simulate(mode) {
  const onRequestFinished=event(),onNavigated=event(),api=event();
  const controls={go:{},chain:{},stop:{},msg:{}},local=[],opens=[];
  const multi=mode.startsWith('chain'),rechecks=[];
  let clock=T+500,here=url+'/pycson-one/',post,first,token=secret;
  let active=true;
  const runtime={id:'e'.repeat(32),getURL:n=>'chrome-extension://'+runtime.id+'/'+n,onMessage:api};
  const sender={id:runtime.id,url:runtime.getURL('panel.html')};
  const tabs={
    get(n,reply){reply({active:mode!=='background',incognito:false})},
    update(n,msg,cb){
      assert.equal(n,23);
      const g=goods[opens.length%4];
      assert.equal(msg.url,'https://buff.163.com/goods/'+g+'#tab=buying');
      opens.push(g);cb();
      const current=opens.length===10&&multi?mode.slice(6):opens.length===14&&mode==='chain-D-cache'?'cache':opens.length===2?mode:opens.length===6&&mode.startsWith('second-')?mode.slice(7):'ok';
      here=msg.url.split('#')[0];
      if(current==='redirect')here='https://buff.163.com/account';
      onNavigated.fire(here);
      if(current==='stop')controls.stop.onclick();
      if(current==='late')clock+=30010;
      clock+=200;
      onRequestFinished.fire({request:{method:'POST',url:'https://buff.163.com/market/sell'}});
      const row=fixture(current==='mix'?goods[0]:g,clock-100,current);
      onRequestFinished.fire(row);
      if(current==='double')onRequestFinished.fire(row);
    }
  };
  vm.runInNewContext(src('route'),{chrome:{tabs,runtime}});
  api.fire({tabId:23,goods:goods[0],task:'one-nav'},{...sender,url:'https://not-panel.invalid'},()=>assert.fail());
  api.fire({tabId:23,goods:234,task:'one-nav'},sender,()=>assert.fail());
  assert.equal(opens.length,0);
  runtime.sendMessage=(m,cb)=>api.fire(m,sender,cb);
  class VirtualDate extends Date{static now(){return clock}}
  const inspectedWindow={tabId:23,eval(expr,cb){
    if(expr.includes("location.hostname"))return cb(mode==='wrongStart'?'':here+'#'+token);
    if(expr==='location.origin+location.pathname')return cb(here);
    assert(expr.startsWith('(function rendered('));
    if((mode==='captcha' && opens.length===2)||(mode==='chain-block'&&opens.length===8&&local.length===4))return cb({blocked:true});
    if(mode==='chain-ok'&&expr.includes(',[')){
      const g=opens.at(-1);
      return cb({values:Array.from({length:5},(_,i)=>[30000-i*100,1]).reverse(),
        actions:Array.from({length:5},(_,i)=>({oid:'order_private_'+g+'_'+i,buyer:'alias_private_'+i,own:false})).reverse(),
        resource:true,orderKeys:Array.from({length:5},(_,i)=>'order_private_'+g+'_'+i).reverse()});
    }
    cb({values:Array.from({length:5},(_,i)=>[30000-i*100,1])});
  }};
  const context=vm.createContext({Date:VirtualDate,
    chrome:{runtime,devtools:{network:{onRequestFinished,onNavigated},inspectedWindow}},
    document:{getElementById:n=>controls[n]},URL,TextEncoder,AbortController,
    crypto:require('node:crypto').webcrypto,
    setTimeout(f,ms){if(ms<=800){clock+=ms;return setImmediate(f)}return setTimeout(f,ms)},
    clearTimeout,
    fetch:async(s,opt)=>{
      assert.equal(s,url+['/arm','/first','/finish','/next','/observe','/next','/observe'][local.length]);local.push(s);
      assert.equal(opt.credentials,'omit');assert.equal(opt.redirect,'error');
      assert.equal(opt.headers['X-Pycson'],secret);
      assert.doesNotMatch(opt.body,/private|do-not-log|https:|127\.0\.0\.1/);
      if(local.length===1)assert.deepEqual(JSON.parse(opt.body),multi?{follow:true,prefix:true}:{});
      if(local.length===2)first=JSON.parse(opt.body);
      if(local.length===3)post=JSON.parse(opt.body);
      let end=T,label='',more=false;
      if(multi){
        if(local.length===3)more=mode!=='chain-B-fail';
        if(local.length===4||local.length===6){
          const n=local.length===4?1:2;
          clock=T+n*60000+500;end=T+n*60000;label=n===1?'C':'D';
          more=mode!=='chain-missing';if(mode==='chain-cancel')controls.stop.onclick();
        }
        if(local.length===5||local.length===7){
          const body=JSON.parse(opt.body);
          rechecks.push(body);
          assert.equal(body.record.start,T+rechecks.length*60000);
          assert.deepEqual(body.record.pages[0].paired,post.record.pages[0].paired);
          assert.equal(body.record.pages[0].diagnostic.rows[0].user,post.record.pages[0].diagnostic.rows[0].user);
          more=local.length===5&&mode!=='chain-C-fail';
        }
      }
      return {ok:true,json:async()=>({ok:true,end,released:T+300,until:T+28000,label,more,matched:true,skip:mode==='skip',again:mode!=='thin',after:clock+2000})};
    }});
  for(const n of ['audit','observe','panel'])vm.runInContext(src(n),context);
  await controls[multi?'chain':'go'].onclick();
  assert.equal(onRequestFinished.left()+onNavigated.left(),0);
  const expected={'chain-ok':[16,7],'chain-B-fail':[8,3],'chain-missing':[8,4],'chain-cancel':[8,4],'chain-block':[8,4],
    'chain-C-fail':[12,5],'chain-D-cache':[14,6]}[mode]||[10,4];
  const want=multi?expected[0]:mode==='ok'?8:mode.startsWith('second-')?6:mode==='thin'?4:['wrongStart','skip','background'].includes(mode)?0:2;
  assert.equal(opens.length,want,mode+' '+controls.msg.textContent);
  assert.equal(local.length,multi?expected[1]:mode==='ok'?3:mode==='wrongStart'?0:want>=4?2:1,mode);
  if(post){
    assert(post.record.pages.every(p=>p.paired.every(m=>m.ep.length===5&&m.tm.length===2&&!Object.hasOwn(m,'expires_ms'))));
    assert.equal(post.profiles.consistent_across_titles,5);assert.equal(post.profiles.exact,0);
    assert.equal(post.profiles.different,20);assert.equal(post.profiles.keys,5);
    assert.equal(post.rendered.length,4);assert.equal(post.rendered[0].real,0);
    assert.equal(post.record.execution_verified,false);
    assert.equal(post.record.pages[0].diagnostic.rows[0].user,post.record.pages[2].diagnostic.rows[0].user);
    assert.equal(post.record.pages[0].stats.admissible,0);
  }
  console.log('PASS',mode,'product navigations',opens.length,'posted',Boolean(post));
  if(post){
    assert.equal(first.record.pages[0].diagnostic.rows[0].user,post.record.pages[0].diagnostic.rows[0].user);
    assert.deepEqual(first.record.pages[0].paired,post.record.pages[0].paired);
    assert(first.record.stop+2000<=post.record.pages[0].stamp[0]);
  }
  return {first,second:post,rechecks};
}
async function main(){
  const parsed=await proof.pair.bind(payload(goods[0],T),async()=>null);
  assert(parsed.every(m=>!Object.hasOwn(m,'expires_ms')));
  console.log('PASS no absolute expiry exported');
  const f=proof.profiles();
  for(const [goods_id,key,nested] of [[1,'123',123],[2,'123','456'],[3,'999','456'],[4,'555',null]]){
    f.add(JSON.stringify({data:{items:[{user_id:key,goods_id}],user_infos:{[key]:{user_id:nested}}}}));
  }
  assert.deepEqual(f.summary(),{count:4,exact:0,typed:1,different:2,unknown:1,keys:2,nested:2,split_keys:1,
      shared_nested:1,consistent_across_titles:0});
  const row=(n,r,b)=>({fen:300,num:['integer',n],real:['integer',r],frozen:['integer',b]});
  let rr=[row(4,1,1),row(5,2,0)];
  const d=proof.quantities(rr,{values:[[300,3],[300,2]]});
  assert.equal(d.unfilled,2);assert.equal(d.ambiguous,2);assert.equal(d.num+d.real+d.unfrozen,0);
  assert.equal(proof.quantities(rr,{values:[[400,3],[300,2]]}).status,'price_mismatch');
  assert.equal(proof.quantities(rr,{values:[[400,3]]}).status,'not_read');
  console.log('PASS ambiguous equal prices, missing rows, mismatched prices, quantity discriminator, profile conflicts');
  const page={paired:[{},{}],diagnostic:{rows:rr}};
  proof.pair.display(page,{values:[[300,3],[300,2]]});
  assert.deepEqual(page.paired,[{shown:null},{shown:null}]);
  proof.pair.display(page,{values:[[300,3],[300,3]]});
  assert.deepEqual(page.paired,[{shown:3},{shown:3}]);
  const data=await simulate('ok');
  const again=await simulate('ok');
  assert.notEqual(data.first.record.pages[0].diagnostic.rows[0].user,again.first.record.pages[0].diagnostic.rows[0].user);
  console.log('PASS new session uses fresh pseudonyms');
  for(const t of ['second-login','second-cache','second-stop','second-double','second-late','thin','wrongStart','skip','background','stop','mix','double','redirect','late','refuse','old','cache','login','captcha'])await simulate(t);
  const chain=await simulate('chain-ok');
  for(const r of [chain.first,chain.second,...chain.rechecks]){
    assert(r.record.pages.every(p=>p.screen.kind==='keyed'&&p.screen.cells.length===5));
  }
  console.log('PASS panel 16 keyed pages through one session-scoped HMAC with no plaintext IDs');
  for(const status of ['B-fail','missing','cancel','block','login','redirect','cache','late','double','stop','C-fail','D-cache'])await simulate('chain-'+status);
  if(process.argv[3])fs.writeFileSync(process.argv[3],JSON.stringify(chain),{flag:'wx'});
  if(process.argv[2])fs.writeFileSync(process.argv[2],JSON.stringify(data),{flag:'wx'});
}
main().catch(e=>{console.error(e);process.exitCode=1});
