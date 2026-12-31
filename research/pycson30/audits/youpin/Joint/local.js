// Runs only in an isolated offline about:blank context. Never load this into a market page.
const batch=[[],[],[],[]];
function accept({i,request,body,clock,table,at,begin}){
  clock.startedDateTime=new Date(clock.startedDateTime).toISOString();
  const binding=PC.bind({request});
  if(binding.product!==i||binding.custom)throw Error('binding');
  const stamp=UU.stamp(clock,at,begin);
  const p=PC.read(UU.parse(body),binding,stamp);
  const pages=batch[i];
  PC.align(p,table,at,pages[0]?.table?.at??begin);
  pages.push(p);
  return {rows:p.rows,clock:!!stamp,match:p.table?.status,positive:p.pc_source?.positive_rows,
    user:p.shapes.userId,wear:p.wear,quantity:p.quantity};
}
function finishBatch(begin){
  const items=batch.map((pages,i)=>{
    if(pages.length!==2)throw Error('reads');
    const pair=PC.compare(...pages);
    const r=Four.digest(i,{reason:'two_reads',pages,pair});
    pages.forEach(PC.forget);
    return r;
  });
  return Four.evaluate(items,begin);
}
