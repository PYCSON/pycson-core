// Synthetic before/after using the same five account codes, six distinct orders.
// Optional first argument is a trusted local previous Panel/pc.js from this project.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const js=name=>fs.readFileSync(__dirname+'/../Panel/'+name+'.js','utf8');
const rows=Array.from({length:6},(_,i)=>({
  purchaseNo:String(9010000000000000000n+BigInt(i)),userId:222222+Math.max(1,i),
  purchasePrice:String(38+i),surplusQuantity:1+i,abradeText:'synthetic wear label'
}));
function run(code,book){
  const pc=vm.runInNewContext([js('audit'),js('display'),code,'PC'].join('\n'));
  const pages=[book,book.slice().reverse()].map((items,i)=>{
    const start=1000+3000*i;
    const p=pc.read({data:{purchaseOrderResponseList:items}},{product:3,size:30,custom:false},
      {start,end:start+110,date:start});
    pc.align(p,{origin:start-500,pairs:items.map(r=>[+r.purchasePrice*100,r.surplusQuantity])},start+250,i*1250);
    return p;
  });
  const pair=pc.compare(...pages);
  return {quantity:pages[0].quantity,display_models:pair.table_models,repeat_codes:pair.links[0].repeat_codes,
    with_range_fields:pair.links[0].repeat_with_fields,pc_surplus:pair.pc_surplus??null,
    verified:pair.verified_buyers,locked:pair.locked};
}
const out={scope:'synthetic_only'};
if(process.argv[2]){
  const previous=fs.readFileSync(process.argv[2],'utf8').replace(/\r\n/g,'\n');
  assert.equal(require('node:crypto').createHash('sha256').update(previous).digest('hex'),
    '9a20e4bc7adf9e21a2bf40375a564b8386ad037af1828ad1193378db1b47422c');
  out.previous=run(previous,rows);
  assert.equal(out.previous.quantity.missing,6);
  assert.equal(out.previous.display_models.length,0);
  assert.equal(out.previous.repeat_codes,5);
}
out.current=run(js('pc'),rows);
out.partial_control=run(js('pc'),rows.map(r=>({...r,purchaseNum:r.surplusQuantity+1,supplyQuantity:1})));
assert.equal(out.current.pc_surplus.unique_display_codes,5);
assert.equal(out.current.pc_surplus.display_rejects_purchaseNum,false);
assert.equal(out.partial_control.pc_surplus.display_rejects_purchaseNum,true);
for(const x of [out.current,out.partial_control]){
  assert.equal(x.verified,0);assert.equal(x.with_range_fields,0);assert(!x.locked);
}
console.log(JSON.stringify(out,null,2));
