const test=require('node:test'), a=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const src=name=>fs.readFileSync(__dirname+'/../Panel/'+name+'.js','utf8');
const url='https://api.youpin898.com/api/youpin/bff/trade/purchase/order/getTemplatePurchaseOrderListPC';
const base=Date.parse('2026-01-01T00:00:00Z');
const clock=t=>({start:t,end:t+125,date:t});
const make=(n=6)=>Array.from({length:n},(_,i)=>({
  purchaseNo:String(9000000000000000000n+BigInt(i)),userId:970123400+i,
  purchasePrice:'432.17',purchaseNum:3,supplyQuantity:2,remainingQuantity:1,
  minAbrade:0.15,maxAbrade:0.38,templateId:2137,userName:'PRIVATE_LABEL'
}));
const msg=rows=>({data:{purchaseOrderResponseList:rows}});
function event(t=1000,custom={}){
  return {request:{url,method:'POST',postData:{text:JSON.stringify({templateId:2137,pageIndex:1,pageSize:30,...custom})}},
    startedDateTime:new Date(base+t).toISOString(),time:125,response:{status:200,content:{size:2048,mimeType:'application/json'},
    headers:[{name:'Date',value:new Date(base+t).toUTCString()}]}};
}
function environment(){
  const els={save:{disabled:true},stop:{},status:{},product:{value:'3'}};
  let now=base,cb,exported,reads=0;
  const scope=vm.createContext({document:{getElementById:id=>els[id],createElement:()=>({click(){}})},
    chrome:{devtools:{network:{onRequestFinished:{addListener(fn){cb=fn},removeListener(){cb=null}}}}},
    Date:class extends Date{static now(){return now}},setTimeout(){},clearTimeout(){},
    URL:{createObjectURL(){return 'blob:local'}},Blob:class{constructor([s]){exported=s}}});
  for(const n of ['audit','display','pc','pcpanel'])vm.runInContext(src(n),scope);
  const send=(e,body=msg(make()))=>{
    now=Date.parse(e.startedDateTime)+140;
    e.getContent=f=>{reads++;f(JSON.stringify(body),'')};
    if(cb)cb(e);
    a(!/PRIVATE_LABEL|432\.17|9701234|9000000000000|youpin898|OTHER_SECRET/.test(els.status.textContent));
  };
  return {send,window:w=>{scope.chrome.devtools.inspectedWindow=w},reads:()=>reads,finish(){
    if(cb)els.stop.onclick();
    a(!els.save.disabled);els.save.onclick();
    a(!/PRIVATE_LABEL|432\.17|9701234|9000000000000|youpin898|OTHER_SECRET/.test(exported));
    return JSON.parse(exported)
  },...vm.runInContext('({PC,UU})',scope)};
}
test('externally reported route and envelope missed by old panel, price alone proves nothing',()=>{
  const e=environment(),r=event(1000,{templateId:'2137'}),body=msg([{purchasePrice:'1300'}]);
  a(!e.UU.route(r));a.throws(()=>e.UU.inspect(body));
  e.send(r,body);e.send(event(3000),body);
  const out=e.finish();
  a.equal(out.pages[0].product,3);a.equal(out.pages[0].priced,1);
  a.deepEqual(out.pair.links,[]);a.equal(out.verified_buyers,0);
});
test('template binding without English item name, large integers, no third read',()=>{
  const e=environment();
  const b=e.UU.parse(JSON.stringify(msg(make())).replace(/"(9\d{18})"/g,'$1'));
  e.send(event(),b);e.send(event(4000),b);e.send(event(9000));
  const v=e.finish();a.equal(e.reads(),2);a.equal(v.pair.links[0].repeat_with_fields,6);
  a.equal(v.pages[0].unknown_fields_on_rows,6);
  a(!v.locked);a.equal(v.ev,null);a.equal(v.eligible_windows,0);a.equal(v.pair.verified_buyers,0)
});
test('only template list. No arbitrary path or request, no credentials',()=>{
  const e=environment();
  for(const s of ['?key=OTHER_SECRET','/','/my','/new']){
    let r=event();r.request.url+=s;e.send(r)
  }
  for(const s of ['GET','PUT','DELETE']){
    const r=event();r.request.method=s;e.send(r)
  }
  a.equal(e.reads(),0);a.equal(e.finish().pages.length,0)
});
test('read body only after binding first page and checking status',()=>{
  for(const r of [event(1000,{templateId:109917}),event(1000,{pageIndex:2}),event(1000,{pageSize:210}),event()]){
    if(r.request.postData.text===event().request.postData.text)r.response.status=403;
    const e=environment();e.send(r);a.equal(e.reads(),0);a.equal(e.finish().pages.length,0)
  }
  const e=environment(),r=event();delete r.request.postData;
  e.send(r);a.equal(e.reads(),0);a.equal(e.finish().reason,'request_unbound')
});
test('unexplained response or template conflict stops, cannot rescue',()=>{
  for(const b of [{code:403,...msg(make())},msg([]),msg([{templateId:109937}]),msg([{marketHashName:'mismatch'}]),
                  {data:{response:make(),purchaseOrderResponseList:make()}}]){
    const e=environment();e.send(event(),b);e.send(event(4000));a.equal(e.finish().reason,'unsupported_or_error');a.equal(e.reads(),1)
  }
});
test('two passes distinguish changed price, owner change, replacement and duplicate buyers',()=>{
  const e=environment(),b=make();
  e.send(event());b[0].userId=b[1].userId;b[2].purchasePrice='420';b[3].purchaseNo='567';
  e.send(event(4000),msg(b));
  const result=e.finish().pair.links[0];
  a.deepEqual(result,{path:'purchaseNo/userId',matched:5,rebound:1,changed:1,repeat_codes:4,repeat_with_fields:3});
});
test('same buyer six orders, six units or more never six buyers',()=>{
  const b=make(),e=environment();b.forEach(x=>x.userId=b[0].userId);
  for(const t of [1000,5000])e.send(event(t),msg(b));
  a.equal(e.finish().pair.links[0].repeat_with_fields,1)
});
test('different identifier paths are not spliced and order echoes are discarded',()=>{
  const e=environment(),b=make();b.forEach(x=>x.buyerId=x.purchaseNo);
  e.send(event(),msg(b));b.forEach(x=>{x.buyerId=x.userId;delete x.userId});
  e.send(event(3000),msg(b));const out=e.finish();
  a.equal(out.pages[0].shapes.buyerId.order_echo,6);a.equal(out.pair.links[0].matched,0)
});
test('invalid, blank, absent and null are separate. duplicate order ids cannot provide coverage',()=>{
  const e=environment(),b=make();delete b[0].userId;b[1].userId=null;b[2].userId=' ';b[3].userId={};
  b[5].purchaseNo=b[4].purchaseNo;e.send(event(),msg(b));const p=e.finish().pages[0];
  a.deepEqual(p.shapes.userId,{missing:1,null:1,blank:1,other:1,numeric_code:2});a.deepEqual(p.links,[])
});
test('explicit quantity and range required, never infer from difference or empty conditions',()=>{
  const e=environment(),b=make();
  delete b[0].remainingQuantity;delete b[1].remainingQuantity;delete b[1].supplyQuantity;
  delete b[2].minAbrade;b[3].remainingQuantity=2;b[4].remainingQuantity=0;b[4].supplyQuantity=3;b[5].remainingQuantity=true;
  for(const t of [1000,5000])e.send(event(t),{Data:{response:b}});
  const v=e.finish();a.equal(v.pair.links[0].repeat_codes,6);a.equal(v.pair.links[0].repeat_with_fields,0);
  a.deepEqual(v.pages[0].quantity,{difference_only:1,total_only:1,positive_field:1,invalid:2,zero:1})
});
test('filtered page and changed restrictions cannot support the same field set',()=>{
  const e=environment();e.send(event());e.send(event(3000,{typeId:3}));a.equal(e.finish().pair.links[0].repeat_with_fields,0);
  const p=environment();p.send(event());p.send(event(3000),msg(make().map(x=>({...x,maxAbrade:0.32}))));
  a.equal(p.finish().pair.links[0].changed,6)
});
test('frozen time, stale timing, cache or missing date cannot pass as repeated evidence',()=>{
  for(const t of [1000,32000,4000,5000,6000]){
    const e=environment(),r=event(t);
    if(t===4000)r.response._fromDiskCache=true;
    if(t===5000)r.response.headers=[];
    if(t===6000)r.response.headers.push({name:'Age',value:'1'});
    e.send(event());e.send(r);e.send(event(8000));a.equal(e.finish().pair.status,'time_unproven')
  }
});
test('256 two-read comparisons against a direct join and distinct count',()=>{
  const {PC}=environment(),req=PC.bind(event());
  let seed=20261231;
  const draw=n=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return (seed>>>8)%n};
  let below=0,above=0;
  for(let i=0;i<256;i++){
    const first=make(6+draw(14));
    for(const x of first)x.userId=970123400+draw(12);
    const second=structuredClone(first).reverse();
    for(const x of second){
      switch(draw(10)){
        case 0:x.userId=null;break;
        case 1:x.purchasePrice='150';break;
        case 2:x.userId=7777777;break;
        case 3:x.purchaseNo='10000'+draw(100);break;
        case 4:delete x.remainingQuantity;break;
      }
    }
    if(draw(2))second.push({...second[0]});
    const full=new Set();
    for(const x of first){
      const matches=second.filter(y=>y.purchaseNo===x.purchaseNo);
      if(matches.length===1 && JSON.stringify(x)===JSON.stringify(matches[0]))full.add(x.userId)
    }
    const left=PC.read(msg(first),req,clock(1000)),right=PC.read(msg(second),req,clock(4000));
    const v=PC.compare(left,right);
    a.equal(v.links[0].repeat_with_fields,full.size);a.equal(v.verified_buyers,0);
    if(full.size>=5)above++;else below++;
    PC.forget(left);PC.forget(right);a.throws(()=>PC.compare(left,right));
  }
  a(above&&below)
});
test('panel launch wiring, no remote connections or special extension permissions',()=>{
  const manifest=JSON.parse(fs.readFileSync(__dirname+'/../Panel/manifest.json','utf8'));
  a(!manifest.permissions&&!manifest.host_permissions&&!manifest.content_scripts);
  a(manifest.content_security_policy.extension_pages.includes("connect-src 'none'"));
  const pages=[];vm.runInNewContext(src('devtools'),{chrome:{devtools:{panels:{create:(name,icon,p)=>pages.push(p)}}}});
  a.deepEqual(pages,['panel.html','pc.html']);
  const page=fs.readFileSync(__dirname+'/../Panel/pc.html','utf8');
  a.deepEqual([...page.matchAll(/<script src="(.*?)"/g)].map(m=>m[1]),['audit.js','display.js','pc.js','pcpanel.js']);
  a(!/\bfetch\(|XMLHttpRequest|WebSocket|\.getHAR\(/.test(src('pc')+src('pcpanel')));
});

function table(pairs,origin,alter=()=>{}){
  const shown={getBoundingClientRect:()=>({height:12})};
  const group=(k,arr)=>({...shown,querySelectorAll:s=>s===k?arr:[]});
  const cell=innerText=>({...shown,innerText});
  const header=group('th',['饰品','买家','数量','求购单价','操作'].map(cell));
  const rows=pairs.map(([fen,n])=>{
    const buyer={...shown,get innerText(){throw Error('display name read')}};
    return group('td',[cell('法玛斯（StatTrak™） | 纪念碑 (久经沙场)'),buyer,
      cell('x\n'+n),cell('¥'+fen/100),cell('供应')]);
  });
  const scope={location:new URL('https://www.youpin898.com/market/goods-list?gameId=730&listType=20&templateId=2137'),
    URLSearchParams,performance:{timeOrigin:origin},getComputedStyle:()=>({visibility:'visible'}),
    document:{querySelectorAll:s=>s==='[role=tabpanel]'?[group('tr',[header,...rows])]:
      s==='[role=tab][aria-selected=true]'?[cell('当前求购')]:[]}};
  alter(scope,rows);
  return scope;
}
function displayRun(first,second,render=(rows)=>rows.map(r=>[Math.round(+r.purchasePrice*100),r.remainingQuantity]),adjust=()=>{}){
  const e=environment(),req=e.PC.bind(event());
  const pages=[first,second].map((rows,i)=>{
    const t=base+1000+3000*i;
    const p=e.PC.read(msg(rows),req,clock(t));
    const v={origin:t-700,pairs:render(rows,i).reverse()};
    adjust(v,i);
    e.PC.align(p,v,t+300,base+i*1300);
    return p;
  });
  return JSON.parse(JSON.stringify({pages,pair:e.PC.compare(...pages)}));
}
function distinct(){
  return make().map((r,i)=>({...r,purchasePrice:String(40+i),quantity:8}));
}
test('rendered quantity can distinguish total from remaining, not distinguish two equal formulas',()=>{
  const b=distinct(),z=displayRun(b,b.slice().reverse());
  a.deepEqual(z.pair.table_models,['difference','explicit']);
  a.deepEqual(z.pair.links[0].unique_display_by_model,{difference:6,explicit:6});
  a.equal(z.pages[0].table.partial_rows,6);
  a.equal(z.pair.verified_buyers,0);
  a.deepEqual(displayRun(b,b,rows=>rows.map(x=>[+x.purchasePrice*100,3])).pair.table_models,['purchaseNum']);
  a.deepEqual(displayRun(b,b,rows=>rows.map(x=>[+x.purchasePrice*100,8])).pair.table_models,['quantity']);
  b.forEach(x=>{x.supplyQuantity=0;x.remainingQuantity=3});
  a.deepEqual(displayRun(b,b).pair.table_models,['purchaseNum','difference','explicit']);
});
test('six repeated codes, two tied rows reduce unique alignment below five',()=>{
  const b=distinct();b[0].purchasePrice=b[1].purchasePrice;
  const z=displayRun(b,b);
  a.equal(z.pair.links[0].repeat_with_fields,6);
  a.deepEqual(z.pair.links[0].unique_display_by_model,{difference:4,explicit:4});
  b[1].remainingQuantity=2;b[1].supplyQuantity=1;b[2].userId=b[3].userId;
  a.equal(displayRun(b,b).pair.links[0].unique_display_by_model.explicit,5);
});
test('no row-wise switching, inter-page borrowing or incomplete page',()=>{
  const b=distinct();
  for(const fn of [v=>v.pairs.pop(),v=>v.pairs[0][1]=3,(v,i)=>{if(i)v.pairs.forEach(r=>r[1]=3)},
    v=>v.pairs[1][0]++,v=>v.pairs[0][1]=0,v=>v.pairs[2][1]='1']){
    const z=displayRun(b,b,undefined,fn);
    a.deepEqual(z.pair.table_models,[]);a(!z.pair.links[0].unique_display_by_model)
  }
});
test('reject prior document, old table, future navigation, or responses without clocks',()=>{
  const b=distinct(),e=environment();
  for(const origin of [base,base+1299,base+1300,base+4001]){
    a.deepEqual(displayRun(b,b,undefined,(v,i)=>{if(i)v.origin=origin}).pair.table_models,[]);
  }
  for(const [c,at] of [[null,2000],[clock(1000),1124],[clock(1000),4126]]){
    const p=e.PC.read(msg(b),e.PC.bind(event()),c);
    e.PC.align(p,{origin:100,pairs:b.map(r=>[100*r.purchasePrice,1])},at,5);
    a.equal(p.table.status,'unbound')
  }
});
test('display match alone cannot establish quantity or identify changed orders',()=>{
  const b=distinct(),c=structuredClone(b);
  delete b[0].remainingQuantity;delete c[0].remainingQuantity;
  c[1].purchaseNo='12345';c[2].userId=7;c[3].maxAbrade=0.25;
  const z=displayRun(b,c,rows=>rows.map(r=>[100*r.purchasePrice,1]));
  a.deepEqual(z.pair.table_models,['difference']);
  a.equal(z.pair.links[0].unique_display_by_model.difference,2);
  a(!z.pair.locked);a.equal(z.pair.ev,null)
});
test('page function skips buyer cell, rejects changed product, login, quantity or columns',()=>{
  const f=ctx=>vm.runInNewContext(src('display')+'\nmonumentTable()',ctx);
  a.deepEqual(JSON.parse(JSON.stringify(f(table([[14025,7]],55)))),{origin:55,pairs:[[14025,7]]});
  for(const fn of [s=>s.location.search+='&templateId=2137',s=>s.location.hostname='elsewhere.invalid',
    (s,r)=>r[0].querySelectorAll('td')[0].innerText='普通',
    (s,r)=>r[0].querySelectorAll('td')[2].innerText='x 0',
    (s,r)=>r[0].querySelectorAll('td')[4].innerText='登录',
    (s,r)=>r[0].querySelectorAll('td').pop()])a.equal(f(table([[1234,2]],55,fn)),null)
});
test('fixed expression in both DevTools events, no screen or response values exported',()=>{
  const e=environment();
  const b=distinct();let calls=[];
  e.window({eval(expr,cb){
    calls.push(expr);
    cb(vm.runInNewContext(expr,table(b.map(r=>[+r.purchasePrice*100,1]),base+calls.length*1000-500)));
  }});
  e.send(event(),msg(b));e.send(event(3000),msg(b));
  const z=e.finish();
  a.equal(calls.length,2);a.equal(calls[0],calls[1]);a(!calls[0].includes('970123400'));
  a.deepEqual(z.pair.links[0].unique_display_by_model,{difference:6,explicit:6});
  a(!/4000,1|purchasePrice":"/.test(JSON.stringify(z)));
});
test('late result after manual stop cannot change or revive the first capture',()=>{
  const e=environment();let callback;
  e.window({eval(expr,cb){callback=cb}});
  e.send(event());const before=e.finish();
  callback({origin:base+100,pairs:[]});e.send(event(3000));
  a.deepEqual(before,e.finish());a.equal(e.reads(),1);a.equal(before.reason,'manual')
});
