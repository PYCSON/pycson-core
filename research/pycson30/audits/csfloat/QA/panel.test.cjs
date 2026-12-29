'use strict';
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const test=require('node:test'),assert=require('node:assert/strict');
function setup(){
  let saved=null,timer;
  const els={stop:{},status:{},save:{disabled:true}};
  const box=vm.createContext({
    document:{getElementById:id=>els[id],createElement:()=>({click(){}})},
    Blob:class {constructor(parts){this.s=parts.join('')}},
    URL:{createObjectURL(blob){saved=blob.s;return 'blob:local'},revokeObjectURL(){}},
    setTimeout:f=>{timer=f;return 1},clearTimeout:()=>{timer=null}
  });
  box.window=box;
  for(const file of ['mock.js','../Panel/audit.js','../Panel/panel.js'])
    vm.runInContext(fs.readFileSync(path.resolve(__dirname,file),'utf8'),box,{filename:file});
  function read(){
    assert(els.stop.disabled&&!els.save.disabled);
    els.save.onclick();
    assert(!/ordersecret|maskedsecret|8796543|152436|Glock|privateName|sensitive|https:/.test(saved));
    const doc=JSON.parse(saved);
    assert.equal(doc.eligible_windows,0);assert.equal(doc.confirmed_buyers,0);assert.equal(doc.net_ev,null);
    assert.equal(vm.runInContext('cb',box),null);
    return doc
  }
  return {emit:box.emit,box,read,els,expire:()=>timer()}
}
test('blocked paths, stale events and redacted export, 5 orders to 4 distinct candidates',()=>{
 const {emit,box,read}=setup();
 for(const path of ['me/buy-orders','buy-orders/item','listings/8796543/buy-orders?secret=x','listings/8796543'])emit({path});
 emit({method:'POST'});assert.equal(box.bodyReads,0);
 emit();emit();emit({ms:1200});emit({ms:2000,cache:true});assert.equal(box.bodyReads,1);
 emit({ms:3000});const d=read();
 assert.equal(d.samples.length,2);assert.deepEqual(d.comparison.repeat.repeat_candidate_counts,{buyer_id:4});
 assert.equal(d.comparison.repeat.verified_buyers,0)
});
test('missing fill count: four raw, zero after filters',()=>{
 const {emit,read}=setup();emit({missing:true});emit({ms:3000,missing:true});
 const d=read().comparison.repeat;assert.deepEqual(d.raw_repeats,{buyer_id:4});assert.deepEqual(d.repeat_candidate_counts,{})
});
test('collision between products is an alert only',()=>{
 const {emit,read}=setup();emit();emit({ms:4000,id:'8964532',other:true});
 assert.deepEqual(read().comparison,{relation:'another_product',order_key_overlap:5,repeat:null})
});
test('no order numbers collects only structure',()=>{
 const {emit,read}=setup();emit({noOrder:true,extra:true});assert.equal(read().end_reason,'structure_only')
});
test('time outside 30s or inconsistent clocks',()=>{
 for(const [o,reason] of [[{ms:31000},'outside_30s'],[{ms:3000,skew:4000},'clock_disagreement']]){
   const {emit,read,box}=setup();emit();emit(o);assert.equal(read().end_reason,reason);assert.equal(box.bodyReads,1)
 }
});
test('access restrictions and non-json stop before reading',()=>{
 for(const o of [{status:403},{status:429},{status:302},{type:'text/html'}]){
   const {emit,box,els}=setup();emit(o);assert.equal(box.bodyReads,0);assert(els.stop.disabled&&els.save.disabled)
 }
});
test('manual stop and both expiry paths',()=>{
 const a=setup();a.els.stop.onclick();assert(a.els.save.disabled);
 const b=setup();b.expire();assert(b.els.stop.disabled&&b.els.save.disabled);
 const c=setup();c.emit();c.expire();assert.equal(c.read().end_reason,'single')
});
test('manifest, local scripts, no network privileges',()=>{
 const m=require('../Panel/manifest.json');assert(!m.permissions&&!m.host_permissions);
 assert.match(m.content_security_policy.extension_pages,/connect-src 'none'/);
 const read=f=>fs.readFileSync(path.resolve(__dirname,'../Panel',f),'utf8');
 for(const id of ['status','stop','save'])assert(read('panel.html').includes('id="'+id+'"'));
 for(const f of ['devtools.js','audit.js','panel.js'])assert(!/fetch\(|XMLHttpRequest|WebSocket|sendBeacon|\.cookies|\.storage/.test(read(f)));
 const panels=[];vm.runInNewContext(read('devtools.js'),{chrome:{devtools:{panels:{create:(...v)=>panels.push(v)}}}});
 assert.deepEqual(panels,[['PYCSON CF','','panel.html']])
});
