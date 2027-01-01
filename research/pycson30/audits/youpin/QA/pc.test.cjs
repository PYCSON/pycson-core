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
  a.deepEqual([...page.matchAll(/<script src="(.*?)"/g)].map(m=>m[1]),['audit.js','display.js','pc.js','four.js','pcpanel.js']);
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
function displayRun(first,second,render=(rows)=>rows.map(r=>[Math.round(+r.purchasePrice*100),r.remainingQuantity]),adjust=()=>{},targets=null){
  const e=environment(),req=e.PC.bind(event());
  const pages=[first,second].map((rows,i)=>{
    const t=base+1000+3000*i;
    const p=e.PC.read(msg(rows),req,clock(t),true);
    const v={origin:t-700,pairs:render(rows,i).reverse()};
    adjust(v,i);
    e.PC.align(p,v,t+300,base+i*1300);
    return p;
  });
  return JSON.parse(JSON.stringify({pages,pair:e.PC.compare(...pages,targets)}));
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

// Source-shaped synthetic rows: the PC implementation reads surplusQuantity, not
// surplusNum.  No market records.  A wear label is deliberately not a range.
function nativeBook(){
  return distinct().map(({purchaseNo,userId,purchasePrice,userName},i)=>({
    purchaseNo,userId,purchasePrice,userName,surplusQuantity:i+1,abradeText:'PRIVATE_TERMS'
  }));
}
const shownSurplus=rows=>rows.map(r=>[100*Number(r.purchasePrice),Number(r.surplusQuantity)]);
const nativeRun=(b,c=b)=>displayRun(b,c,shownSurplus);
test('PC surplus field connects five distinct repeat codes without inferring bounds from wear labels',()=>{
  const b=nativeBook();b[0].userId=b[1].userId;
  const c=structuredClone(b).reverse();c[0].userName='OTHER_SECRET';
  const {pages,pair}=nativeRun(b,c);
  a.deepEqual(pages[0].pc_source,{positive_rows:6,reconciled_rows:0,partial_rows:0,text_only_rows:6});
  a.equal(pair.links[0].repeat_with_fields,0);
  a.equal(pair.pc_surplus.stable_positive_codes,5);
  a.equal(pair.pc_surplus.unique_display_codes,5);
  a.equal(pair.pc_surplus.numeric_range_codes,0);
  a.equal(pair.pc_surplus.text_without_range_codes,5);
  a(!pair.pc_surplus.display_rejects_purchaseNum);
  a.equal(pair.verified_buyers,0);a(!pair.locked);a.equal(pair.ev,null);
  a(!/PRIVATE_|OTHER_SECRET|9701234|900000000000/.test(JSON.stringify({pages,pair})));
});
test('complete total and consistent positive supply distinguish the total hypothesis',()=>{
  const b=nativeBook().map(x=>({...x,purchaseNum:x.surplusQuantity+1,supplyQuantity:1,
    minAbrade:0.15,maxAbrade:0.38}));
  const z=nativeRun(b);
  a(z.pair.pc_surplus.display_rejects_purchaseNum);
  a.equal(z.pair.pc_surplus.partial_display_codes,6);
  a.equal(z.pair.pc_surplus.numeric_range_codes,6);
  a.equal(z.pair.links[0].repeat_with_fields,6);
  a.equal(z.pair.verified_buyers,0);
  const showTotal=rows=>rows.map(r=>[100*r.purchasePrice,r.purchaseNum]);
  const total=displayRun(b,b,showTotal).pair.pc_surplus;
  a(!total.display_matched);a.equal(total.unique_display_codes,null);
  delete b[0].purchaseNum;
  a(!nativeRun(b).pair.pc_surplus.display_rejects_purchaseNum);
  b.forEach(x=>{x.supplyQuantity=0;x.purchaseNum=x.surplusQuantity});
  a(!nativeRun(b).pair.pc_surplus.display_rejects_purchaseNum);
});
test('one fewer, one higher and four stable are separate; never infer trades',()=>{
  const b=nativeBook(),c=structuredClone(b);
  c[1].surplusQuantity--;c[2].surplusQuantity++;
  const z=nativeRun(b,c).pair.pc_surplus;
  a.equal(z.lower_rows,1);a.equal(z.higher_rows,1);a.equal(z.unique_display_codes,4);
});
test('changes in text, terms, price and unrecognized restrictions invalidate the original',()=>{
  const b=nativeBook(),c=structuredClone(b);
  c[0].abradeText='OTHER_SECRET';c[1].autoReceived=true;c[2].fadeText='x';
  c[3].unknownCriterion='x';c[4].purchasePrice='99';
  const z=nativeRun(b,c).pair.pc_surplus;
  a.equal(z.changed_other_rows,5);a.equal(z.unique_display_codes,1);
});
test('no surplus fallback for generic aliases, malformed counts, zeros or inconsistent totals',()=>{
  const b=nativeBook();
  b[0].remainingQuantity=1;b[1].surplusQuantity=0;b[2].surplusQuantity=true;
  b[3].purchaseNum=5;b[3].supplyQuantity=2;b[4].surplusQuantity='1000';
  b[5].surplusNum=b[5].surplusQuantity;delete b[5].surplusQuantity;
  const z=nativeRun(b);
  a.equal(z.pages[0].pc_source.positive_rows,0);
  a.equal(z.pair.pc_surplus.stable_positive_codes,0);
  a.equal(z.pair.pc_surplus.unique_display_codes,null);
});
test('identical prices and counts, echoed order, missing user or changed owner never establish five',()=>{
  const b=nativeBook();
  b[0].purchasePrice=b[1].purchasePrice;b[0].surplusQuantity=b[1].surplusQuantity;
  b[2].userId=b[3].purchaseNo;b[3].userId=null;b[3].buyerId=12;
  const c=structuredClone(b);c[4].userId=123;
  const z=nativeRun(b,c).pair.pc_surplus;
  a.equal(z.stable_positive_codes,3);a.equal(z.unique_display_codes,1);
});
test('PC source stays separate from generic response list, filtered request, cache or missing table',()=>{
  for(const kind of ['other','extra','cached','no_table']){
    const e=environment(),b=nativeBook(),r=event(5000,kind==='extra'?{typeId:4}:{});
    if(kind==='cached')r.response._fromCache=true;
    e.send(event(),msg(b));e.send(r,kind==='other'?{data:{response:b}}:msg(b));
    const v=e.finish();
    if(kind==='no_table'){
      a.equal(v.pair.pc_surplus.stable_positive_codes,6);a.equal(v.pair.pc_surplus.unique_display_codes,null);
    }else a.equal(v.pair.pc_surplus,undefined);
  }
});
test('real panel callback simulation keeps only aggregate counts for long order strings and partial rows',()=>{
  const e=environment();let calls=0;
  const b=nativeBook().map(r=>({...r,purchaseNum:r.surplusQuantity+1,supplyQuantity:1}));
  e.window({eval(expr,cb){cb(vm.runInNewContext(expr,table(shownSurplus(b),base+500+2000*calls++)))}});
  e.send(event(),msg(b));e.send(event(3000),msg(b.slice().reverse()));
  const z=e.finish();
  a.equal(z.format,'uu_pc_pair_3');a.equal(z.pair.pc_surplus.partial_display_codes,6);
  a(z.pair.pc_surplus.display_rejects_purchaseNum);
  a(!JSON.stringify(z).includes('PRIVATE_TERMS'));
});
test('128 independently enumerated surplus joins with repeated ids, ties and quantity edits',()=>{
  let seed=8901,below=0,above=0;
  function pick(n){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return (seed>>>8)%n}
  for(let turn=0;turn<128;turn++){
    const b=nativeBook();
    if(pick(3)===0)b[2].userId=b[1].userId;
    if(pick(3)===0){b[0].purchasePrice=b[1].purchasePrice;b[0].surplusQuantity=b[1].surplusQuantity}
    const c=structuredClone(b).reverse();
    if(pick(2))c[pick(6)].surplusQuantity++;
    if(pick(3)===0)c[pick(6)].userId=14;
    if(pick(3)===0)c.push({...c[pick(6)]});
    const unique=(xs,x)=>xs.filter(r=>x.purchasePrice===r.purchasePrice&&x.surplusQuantity===r.surplusQuantity).length===1;
    const users=new Set();
    for(const x of b){
      const matches=c.filter(r=>r.purchaseNo===x.purchaseNo);
      if(matches.length===1&&JSON.stringify(matches[0])===JSON.stringify(x)&&unique(b,x)&&unique(c,x))users.add(x.userId);
    }
    const z=nativeRun(b,c);
    a.equal(z.pair.pc_surplus.unique_display_codes,users.size);
    if(users.size>=5)above++;else below++;
  }
  a(above&&below)
});

function deltaControl(edit=()=>{}){
  const b=nativeBook().map(r=>({...r,abradeText:null,surplusQuantity:3,purchaseNum:3,supplyQuantity:0,
    minAbrade:0.15,maxAbrade:0.38}));
  const c=structuredClone(b);
  c[5].surplusQuantity=2;c[5].supplyQuantity=1;
  edit(b,c);
  const targets=[[[40,100],[41,100]]];
  const z=displayRun(b,c.reverse(),shownSurplus,undefined,targets).pair;
  a.equal(z.verified_buyers,0);a.equal(z.eligible_windows,0);a(!z.locked);a.equal(z.ev,null);
  return z.pc_surplus;
}
test('reconciled decrease affects only the hypothetical ladder, even with a repeat user',()=>{
  for(const same of [false,true]){
    const r=deltaControl((b,c)=>{
      if(same)b[5].userId=c[5].userId=b[0].userId;
    });
    a.equal(r.reconciled_decrease_rows,1);
    a.deepEqual(r.whole_band.unique,[5]);
    a.deepEqual(r.whole_band.with_decrease,[same?5:6]);
    a.deepEqual(r.whole_band.ranks,[[4200,4100,4000]]);
    a.deepEqual(r.whole_band.sensitivity,[[4300,4200,4100]]);
  }
});
test('no credit for unreconciled counts, edits, echoed ids, ambiguous or exhausted supply',()=>{
  for(const edit of [
    (b,c)=>delete c[5].supplyQuantity,
    (b,c)=>delete b[5].purchaseNum,
    (b,c)=>{b[5].quantity=c[5].quantity=3},
    (b,c)=>{c[5].supplyQuantity=0;c[5].purchaseNum=2},
    (b,c)=>{c[5].supplyQuantity=0},
    (b,c)=>{c[5].purchasePrice='49'},
    (b,c)=>{c[5].userId=b[1].purchaseNo},
    (b,c)=>{c[5].surplusQuantity=0;c[5].supplyQuantity=3},
    (b,c)=>{b[3].purchasePrice=c[3].purchasePrice=b[5].purchasePrice},
    (b,c)=>{c[5].status='changed'},
    (b,c)=>{b[5].surplusQuantity=1;b[5].supplyQuantity=2}
  ]){
    const r=deltaControl(edit);
    a.equal(r.reconciled_decrease_rows,r.display_matched?0:undefined,String(edit));
    if(!r.display_matched)a.equal(r.whole_band,undefined);
    a.deepEqual(r.whole_band?.ranks,r.whole_band?.sensitivity);
  }
});

function tiedControl(edit=()=>{},screen=()=>{}){
  const b=nativeBook().map((r,i)=>({...r,abradeText:'',surplusQuantity:1,userName:'PRIVATE'+i,
    purchasePrice:i<3?90:40+i,minAbrade:0.15,maxAbrade:0.38}));
  const c=structuredClone(b);
  edit(b,c);
  c.reverse();
  const z=displayRun(b,c,shownSurplus,(v,i)=>{
    v.labels=(i?c:b).map(r=>r.userName).reverse();
    screen(v,i);
  },[[[40,100],[41,100]]]);
  a(!/PRIVATE|9701234|900000000000/.test(JSON.stringify(z)));
  a.equal(z.pair.verified_buyers,0);a(!z.pair.locked);a.equal(z.pair.ev,null);
  return z.pair.pc_surplus;
}
test('tied rows require exact sets regardless of display and raw ordering',()=>{
  const r=tiedControl(undefined,(v,i)=>{if(i)[v.labels[0],v.labels[1]]=[v.labels[1],v.labels[0]]});
  a.equal(r.closed_tie_rows,3);
  a.deepEqual(r.whole_band.unique,[3]);
  a.deepEqual(r.whole_band.with_ties,[6]);
  a.deepEqual(r.whole_band.tie_ranks,[[9000,4500,4400]]);
  a.deepEqual(r.whole_band.sensitivity,[null]);
});
test('one invalid label, swapped account binding or changed terms veto the entire group',()=>{
  for(const label of ['',null,4,'PRIVATE1','OTHER','x*','x…','x...','x\u200b','x\u202e','x'.repeat(129)]){
    const r=tiedControl(undefined,(v,i)=>{if(i)v.labels[0]=label});
    a.equal(r.closed_tie_rows,0);
  }
  for(const edit of [
    (b,c)=>{[c[0].userName,c[1].userName]=[c[1].userName,c[0].userName]},
    (b,c)=>{c[1].unknownCondition=true},
    (b,c)=>{c[0].purchaseNo=c[1].purchaseNo},
    (b,c)=>{c[0].surplusQuantity=2},
    (b,c)=>{for(const rows of [b,c])rows[0].userName='x*'}
  ])a.equal(tiedControl(edit).closed_tie_rows,0);
});
test('account dedup across tied and ordinary groups changes price, never adds a sixth buyer',()=>{
  const r=tiedControl((b,c)=>{for(const rows of [b,c])rows[5].userId=rows[0].userId});
  a.deepEqual(r.whole_band.with_ties,[5]);
  a.deepEqual(r.whole_band.tie_ranks,[[9000,4400,4300]]);
  const s=tiedControl((b,c)=>{for(const rows of [b,c])rows[0].maxAbrade=0.16});
  a.deepEqual(s.whole_band.with_ties,[3]);
});
test('desktop reads buyer text only for ties, extension never does',()=>{
  const scope=table([[4000,1],[4000,1],[4000,2]],55,(_,rows)=>{
    for(const j of [0,1])rows[j].querySelectorAll('td')[1]={...rows[j],innerText:'PRIVATE'+j};
  });
  const read=mode=>JSON.parse(JSON.stringify(vm.runInNewContext(src('display')+'\nmonumentTable(3,'+mode+')',{...scope})));
  a.deepEqual(read(true).labels,['PRIVATE0','PRIVATE1',null]);
  a.equal(read(false).labels,undefined);
});

test('different users inside a tie can still duplicate higher or lower bids',()=>{
  for(const k of [3,4,5]){
    const s=tiedControl((b,c)=>{for(const r of [b,c])r[k].userId=r[0].userId});
    const p=s.account_pressure;
    a.equal(s.closed_tie_rows,3);
    a.equal(p.accounts,5);
    a.deepEqual(p.residual234.map(t=>t.tied_shared_accounts),[0,+(k===5),+(k>=4)]);
    a.deepEqual(p.residual234.map(t=>t.drop_fen),[0,k===5?100:0,k>=4?100:0]);
    a.deepEqual(s.whole_band.group_ranks,s.whole_band.tie_ranks);
  }
});
test('account pressure admits no orphan, rebound or changed order, even at equal prices',()=>{
  const z=tiedControl((b,c)=>{
    b[1].userId=c[1].userId=null;
    c[0].userId=336;
    c[3].conditions='PRIVATE';
    c[4].surplusQuantity=2;
  });
  a.equal(z.account_pressure.rows,2);
  a.deepEqual(z.account_pressure.unmatched,[4,4]);
  a.deepEqual(z.account_pressure.residual234,[null,null,null]);
  a.deepEqual(z.whole_band.group_ranks,[null]);
});
test('check all 203 six-order ownership partitions including cutoff ties against direct enumeration',()=>{
  function* partitions(xs=[]){
    if(xs.length===6){yield xs;return}
    for(let i=0;i<=1+Math.max(-1,...xs);i++)yield* partitions([...xs,i]);
  }
  let count=0;
  for(const owner of partitions()){
    const prices=[81,82,82,81,77,75],qty=[1,1,1,2,3,3];
    const s=tiedControl((b,c)=>{
      for(const rows of [b,c])rows.forEach((r,i)=>{
        r.userId=8300+owner[i];r.purchasePrice=prices[i];r.surplusQuantity=qty[i];
      });
    });
    const order=prices.map((_,i)=>i).sort((i,j)=>prices[j]-prices[i]);
    const ids=order.filter((i,j)=>order.findIndex(k=>owner[k]===owner[i])===j);
    const p=s.account_pressure;
    a.equal(p.accounts,ids.length);
    a.deepEqual(s.whole_band.group_ranks,[ids.length<5?null:ids.slice(2,5).map(i=>100*prices[i])]);
    for(const n of [3,4,5]){
      const cap=prices[order[n-1]],all=order.filter(i=>prices[i]>=cap);
      const distinct=ids.filter(i=>prices[i]>=cap);
      const linked=distinct.filter(i=>owner[1]===owner[i]||owner[2]===owner[i])
        .filter(i=>all.some(k=>owner[k]===owner[i]&&prices[k]!==82));
      a.deepEqual(p.residual234[n-3],{rows:all.length,accounts:distinct.length,
        shortfall:Math.max(0,n-distinct.length),tied_shared_accounts:linked.length,
        drop_fen:ids.length<n?null:100*(cap-prices[ids[n-1]])});
    }
    count++;
  }
  a.equal(count,203);
});

test('unchanged restrictions never reappear via tied or reconciled-decrease sensitivity',()=>{
  for(const patch of [{conditions:'PRIVATE'},{fadeText:'x'},{buyerId:1},{extra:1}]){
    const tied=tiedControl((b,c)=>{for(const r of [b,c])Object.assign(r[1],patch)});
    a.equal(tied.closed_tie_rows,0);
    a.deepEqual(tied.whole_band.with_ties,[3]);
    a.deepEqual(tied.whole_band.tie_ranks,[null]);
    const d=deltaControl((b,c)=>{for(const r of [b,c])Object.assign(r[5],patch)});
    a.equal(d.reconciled_decrease_rows,0);
    a.deepEqual(d.whole_band.sensitivity,d.whole_band.ranks);
  }
});
test('filter individual restrictions before taking the highest price per account',()=>{
  const b=nativeBook().map(r=>({...r,abradeText:null,minAbrade:0.15,maxAbrade:0.38}));
  b[5].userId=b[0].userId;
  b[5].conditions='PRIVATE';
  const r=displayRun(b,structuredClone(b),shownSurplus,undefined,[[[40,100],[41,100]]]).pair.pc_surplus;
  a.deepEqual(r.numeric_screen,{before_accounts:5,after_accounts:5,blocked_rows:{terms:1}});
  a.deepEqual(r.whole_band.ranks,[[4200,4100,4000]]);
  a.deepEqual(r.whole_band.group_ranks,r.whole_band.ranks);
});
