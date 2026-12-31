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
  for(const n of ['audit','pc','pcpanel'])vm.runInContext(src(n),scope);
  const send=(e,body=msg(make()))=>{
    now=Date.parse(e.startedDateTime)+140;
    e.getContent=f=>{reads++;f(JSON.stringify(body),'')};
    if(cb)cb(e);
    a(!/PRIVATE_LABEL|432\.17|9701234|9000000000000|youpin898|OTHER_SECRET/.test(els.status.textContent));
  };
  return {send,reads:()=>reads,finish(){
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
  a.deepEqual([...page.matchAll(/<script src="(.*?)"/g)].map(m=>m[1]),['audit.js','pc.js','pcpanel.js']);
  a(!/\bfetch\(|XMLHttpRequest|WebSocket|\.getHAR\(/.test(src('pc')+src('pcpanel')));
});
