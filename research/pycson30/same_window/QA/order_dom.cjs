'use strict';
// Exercise the exact string sent to the inspected page. No navigation or network.
const assert=require('node:assert/strict'),vm=require('node:vm');
const src=require('../Panel/observe.js').rendered.toString();
const location={origin:'https://buff.163.com',pathname:'/goods/968397'};
const timing=[1000,1250,1500];
function read(over={}){
  const e={name:location.origin+'/api/market/goods/buy_order?game=csgo&goods_id=968397&page_num=1',
    initiatorType:'xmlhttprequest',startTime:249,responseEnd:499,workerStart:0,transferSize:1000,...over.event};
  const performance={timeOrigin:1001,now:()=>550,getEntriesByType:()=>over.twice?[e,e]:[e],...over.perf};
  const attr=d=>({hasAttribute:k=>Object.hasOwn(d,k),getAttribute:k=>d[k]});
  const tr=(labels,d={},child={},id='')=>({...attr(d),id,cells:labels.map(innerText=>({innerText})),
    querySelectorAll:()=>[attr(child)],offsetHeight:22});
  const rows=[tr(['买家','数量','求购单价',over.duplicateHead?'数量':'操作']),
    tr(['hidden','2',over.price??'¥2,000.50'],over.key??{'data-buy-order-id':'a11'},over.child),
    tr(['hidden','1','￥193'],{}, {}, 'buy_order_b22'),{offsetHeight:0}];
  const table={rows,offsetHeight:120,offsetWidth:550};
  const document={querySelector:()=>null,
    querySelectorAll:s=>s==='table'?(over.dual?[table,table]:[table]):[]};
  const out=vm.runInNewContext('('+src+')(968397,'+JSON.stringify(timing)+')',
      {URL,location,performance,document});
  return JSON.parse(JSON.stringify(out));
}
assert.deepEqual(read(),{orderKeys:['a11','b22'],values:[[200050,2],[19300,1]],resource:true});
assert.deepEqual(read({key:{},child:{'data-buy-orderid':'a11'}}),read());
assert.equal(read({key:{'data-user-id':'foo'}}).orderKeys[0],null);
assert.equal(read({child:{'data-buy-order-id':'c33'}}).orderKeys[0],false);
assert.equal(read({dual:true}),null);
assert.equal(read({duplicateHead:true}),null);
assert.equal(read({price:'¥2,2,2'}),null);
for(const over of [{twice:true},{event:{transferSize:0}},{event:{workerStart:1}},{event:{responseEnd:400}},
  {event:{startTime:10}},{event:{initiatorType:'img'}},{perf:{timeOrigin:990}},{perf:{now:()=>480}},
  {event:{name:location.origin+'/api/market/goods/buy_order?game=csgo&goods_id=968397&page_num=2'}}])
  assert.equal(read(over).resource,false);
console.log('PASS injected reader, explicit IDs only, table and navigation ambiguity, timing, cache and worker exclusions (simulated DOM)');
