const test=require('node:test'),a=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const {BroadcastChannel}=require('node:worker_threads');
const {randomUUID}=require('node:crypto');
const {setTimeout:wait}=require('node:timers/promises');
const src=f=>fs.readFileSync(__dirname+'/../Panel/'+f+'.js','utf8');
const ids=[109917,109937,50146,2137];
const names=['格洛克 18 型','M4A1消音版','AWP','法玛斯'].map((s,i)=>s+'（StatTrak™） | '+['大金牙','蒸汽波','野火','纪念碑'][i]+' (久经沙场)');
const start=Date.UTC(2026,0,1);
const path='https://api.youpin898.com/api/youpin/bff/trade/purchase/order/getTemplatePurchaseOrderListPC';
const rows=i=>Array.from({length:5},(_,j)=>({templateId:ids[i],purchaseNo:String(9000000000000000000n+BigInt(j)),
  userId:98654321+j,purchasePrice:716+j,surplusQuantity:1,minAbrade:0.15,maxAbrade:0.38,userName:'PRIVATE'}));
const clock=t=>({start:t,end:t+100,date:Math.floor(t/1000)*1000});
const face=(t,b)=>({origin:t-700,pairs:b.map(x=>[x.purchasePrice*100,x.surplusQuantity])});
const api=vm.runInNewContext(['audit','display','pc','four'].map(src).join('\n')+'\n;({PC,Four,UU})');
function batch(change=()=>{}){
  return ids.map((id,i)=>{
    const pages=[0,1].map(j=>{
      const b=rows(i),t=start+1000+4000*j+i*20;
      change(b,i,j);
      if(j)b.reverse();
      const p=api.PC.read({data:{purchaseOrderResponseList:b}},{product:i,size:30,custom:false},clock(t));
      api.PC.align(p,face(t,b),t+140,start);
      return p;
    });
    const pair=api.PC.compare(...pages);
    pages.forEach(api.PC.forget);
    return api.Four.digest(i,{pages,pair,reason:'two_reads'});
  });
}
const join=items=>api.Four.evaluate(items,start);
test('four synchronous pairs only give possible common wear, never confirmations',()=>{
  const z=join(batch());
  a.equal(z.status,'unique_range_candidates');a.equal(z.unique.length,1);
  a.equal(z.verified_buyers,0);a(!z.locked);a.equal(z.ev,null);a.equal(z.eligible_windows,0);
  a(!/PRIVATE|9000000000|98654321|71600/.test(JSON.stringify(z)));
});
test('only the tied-group optimistic range survives a repeated price/count',()=>{
  const z=join(batch((b,i)=>{if(i===1)b[1].purchasePrice=b[0].purchasePrice}));
  a.equal(z.status,'grouped_only');a.equal(z.unique.length,0);a.equal(z.items[1].stats.unique_display_codes,3)
});
test('individual five-account bands can be disjoint between products',()=>{
  const b=batch((b,i)=>b.forEach(x=>{if(i===0)x.maxAbrade=0.25;if(i===3)x.minAbrade=0.2}));
  a(b.every(p=>p.stats.five_ranges.unique.length===1));
  a.equal(join(b).status,'no_common_numeric_support')
});
test('one missing range, changed order, changed owner or duplicate buyer blocks joint support',()=>{
  for(const edit of [x=>delete x.maxAbrade,x=>x.purchaseNo='123',x=>x.userId=23,x=>x.userId=98654322,x=>x.purchasePrice=123]){
    const b=batch((rows,i,j)=>{if(i===2&&j)edit(rows[0])});
    a.equal(join(b).status,'no_common_numeric_support')
  }
});
test('fail on mixed sweeps and on a shared-clock contradiction even when local pairs work',()=>{
  const b=batch();b[1].times[1].origin=b[3].times[0].at;a.equal(join(b).status,'mixed_rounds');
  const c=batch();c[1].times.forEach(t=>t.date+=2000);a.equal(join(c).status,'clock_conflict');
  const d=batch();d[2].times[1].date=d[0].times[0].date;a.equal(join(d).status,'date_not_separated');
});
test('duplicate product, old document, missing time, long sweep and missing display cannot be joined',()=>{
  let b=batch();b[2]=b[1];a.equal(join(b).status,'incomplete');
  b=batch();b[2].times[0].origin=start;a.equal(join(b).status,'unbound');
  b=batch();delete b[2].times[0].date;a.equal(join(b).status,'unbound');
  b=batch();for(const k of ['date','start','end','at','origin'])b[3].times[1][k]+=26000;
  a.equal(join(b).status,'outside_30s');
  b=batch();b[1].stats=null;a.equal(join(b).status,'missing_display_join')
});
test('Chromium response service worker and cache evidence reject clocks',()=>{
  const t=start+1000;
  for(const flag of ['_fetchedViaServiceWorker','_responseCacheStorageCacheName','_serviceWorkerResponseSource']){
    const e={startedDateTime:new Date(t).toISOString(),time:100,response:{headers:[{name:'date',value:new Date(t).toUTCString()}]}};
    a(api.UU.stamp(e,t+140,start));e.response[flag]=true;a.equal(api.UU.stamp(e,t+140,start),null)
  }
});
function page(i,b,t){
  const shown={getBoundingClientRect:()=>({height:20})},cell=innerText=>({...shown,innerText});
  const group=(tag,list)=>({...shown,querySelectorAll:s=>s===tag?list:[]});
  const lines=b.map(r=>group('td',[cell(names[i]),{...shown,get innerText(){throw Error('private')}},
    cell('x\n'+r.surplusQuantity),cell('¥'+r.purchasePrice),cell('供应')]));
  const head=group('th',['饰品','买家','数量','求购单价','操作'].map(cell));
  return {document:{querySelectorAll:s=>s==='[role=tabpanel]'?[group('tr',[head,...lines])]:
    s==='[role=tab][aria-selected=true]'?[cell('当前求购')]:[]},getComputedStyle:()=>({visibility:'visible'}),
    URLSearchParams,location:new URL('https://www.youpin898.com/market/goods-list?gameId=730&listType=20&templateId='+ids[i]),
    performance:{timeOrigin:t-700}};
}
test('all four fixed expressions bound to the correct template and title',()=>{
  for(let i=0;i<4;i++)for(let j=0;j<4;j++){
    const p=page(j,rows(j),start+1000);
    const v=vm.runInNewContext(src('display')+'\nmonumentTable('+i+')',p);
    if(i===j)a.equal(v.pairs.length,5);else a.equal(v,null);
  }
});
function panel(i,pool){
  const els={joint:{},bundle:{disabled:true},progress:{},save:{},stop:{},status:{},product:{value:String(i)}};
  let send,now=start,ctx,exported;
  const scope=vm.createContext({document:{getElementById:k=>els[k],createElement:()=>({click(){}})},
    crypto:{randomUUID}, BroadcastChannel:class extends BroadcastChannel{constructor(k){super(k);pool.push(this)}},
    chrome:{devtools:{network:{onRequestFinished:{addListener:f=>send=f,removeListener(){send=null}}},
      inspectedWindow:{eval:(expr,cb)=>cb(vm.runInNewContext(expr,ctx))}}},
    Date:class extends Date{static now(){return now}},setTimeout(){},clearTimeout(){},
    URL:{createObjectURL:()=>'blob:local'},Blob:class{constructor([s]){exported=s}}});
  for(const n of ['audit','display','pc','four','pcpanel'])vm.runInContext(src(n),scope);
  return {els,read(j){
    const b=rows(i),t=start+1000+j*4000+i*20;now=t+140;ctx=page(i,b,t);
    send({request:{url:path,method:'POST',postData:{text:JSON.stringify({templateId:ids[i],pageIndex:1,pageSize:30})}},
      response:{status:200,content:{mimeType:'application/json'},headers:[{name:'date',value:new Date(t).toUTCString()}]},
      startedDateTime:new Date(t).toISOString(),time:100,getContent:cb=>cb(JSON.stringify({data:{purchaseOrderResponseList:b}}),'')})
  },output(){els.bundle.onclick();return JSON.parse(exported)}};
}
async function until(check){
  for(let i=0;i<100;i++){if(check())return;await wait(10)}
  a.fail('no channel result')
}
test('four local channel endpoints and eight simulated network events produce one export',async()=>{
  const pool=[];
  try{
    const tabs=ids.map((_,i)=>panel(i,pool)),lead=tabs[3];
    lead.els.joint.onclick();
    await until(()=>lead.els.progress.textContent.includes('联查 4/4'));
    tabs.forEach(t=>t.read(0));await until(()=>lead.els.progress.textContent.includes('首遍 4/4'));
    tabs.forEach(t=>t.read(1));await until(()=>!lead.els.bundle.disabled);
    a.equal(tabs.filter(t=>!t.els.bundle.disabled).length,1);
    a.equal(lead.output().status,'unique_range_candidates');
    a(!/PRIVATE|9000000000|98654321|71600/.test(JSON.stringify(lead.output())));
  }finally{pool.forEach(c=>c.close())}
});
test('another session cannot supply the missing fourth product',async()=>{
  const pool=[];
  try{
    const lead=panel(3,pool);panel(0,pool);panel(1,pool);
    lead.els.joint.onclick();
    await until(()=>lead.els.progress.textContent.includes('联查 3/4'));
    pool[2].postMessage({session:'unrelated',kind:'join',product:2});
    await wait(30);a(lead.els.progress.textContent.includes('联查 3/4'));
    pool[1].postMessage({session:'unrelated',kind:'done',product:2,data:{}});
    a(lead.els.bundle.disabled);
  }finally{pool.forEach(c=>c.close())}
});
test('same product in two panels aborts, cannot substitute another product',async()=>{
  const pool=[];
  try{
    const lead=panel(3,pool);panel(0,pool);panel(0,pool);panel(2,pool);
    lead.els.joint.onclick();await until(()=>!lead.els.bundle.disabled);
    a.equal(lead.output().status,'duplicate_product');
  }finally{pool.forEach(c=>c.close())}
});

test('unchanged unresolved terms veto fifth account across both reads and all four products',()=>{
  for(const [reason,patch] of [
    ['terms',{conditions:{pattern:'PRIVATE'}}],['terms',{conditions:[]}],
    ['terms',{fadeText:'PRIVATE'}],['terms',{abradeText:'PRIVATE'}],
    ['account',{buyerId:98654322}],['account',{buyerUserId:null}],
    ['account',{userInfo:{userId:3}}],['account',{buyer:{userId:'3'}}],
    ['product',{commodityName:names[1]}],['quantity',{quantity:1}],
    ['other',{status:0}],['other',{typeId:7}],['other',{PRIVATE:true}],
    ['other',{autoReceived:true,autoAccept:0}]
  ]){
    const z=join(batch((b,i)=>{if(i===0)Object.assign(b[0],patch)}));
    a.equal(z.status,'no_common_numeric_support');
    const counts=z.items[0].stats.numeric_screen;
    a.equal(counts.before_accounts,5);a.equal(counts.after_accounts,4);
    a.equal(counts.blocked_rows[reason],1);
    a(!/PRIVATE|9865432|900000000000/.test(JSON.stringify(z)));
  }
});
test('consistent extra identifiers do not multiply accounts and empty text adds no restriction',()=>{
  const z=join(batch((b,i)=>b.forEach(r=>Object.assign(r,{buyerId:String(r.userId),
    buyer:{userId:r.userId},commodityName:names[i],abradeText:'',fadeText:null,autoReceived:1}))));
  a.equal(z.status,'unique_range_candidates');
  for(const x of z.items)a.equal(x.stats.numeric_screen.after_accounts,5);
  a(!z.locked);a.equal(z.verified_buyers,0);
});
