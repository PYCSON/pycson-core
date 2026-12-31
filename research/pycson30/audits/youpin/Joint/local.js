// Runs only in an isolated offline about:blank context. Never load this into a market page.
const batch=[[],[],[],[]];
function accept({i,request,body,clock,table,at,begin}){
  clock.startedDateTime=new Date(clock.startedDateTime).toISOString();
  const binding=PC.bind({request});
  if(binding.product!==i)throw Error('binding');
  const stamp=UU.stamp(clock,at,begin);
  const p=PC.read(UU.parse(body),binding,stamp);
  const pages=batch[i];
  PC.align(p,table,at,pages[0]?.table?.at??begin);
  // A filtered page may diagnose the source but may never complete a pair.
  if(binding.custom)PC.forget(p);
  else pages.push(p);
  const link=p.links.find(x=>x.order==='purchaseNo'&&x.buyer==='userId');
  return {rows:p.rows,clock:!!stamp,match:p.table?.status,positive:p.pc_source?.positive_rows,
    filtered_or_extra:binding.custom,order:p.shapes.purchaseNo,
    linked_rows:link?.linked_rows??0,linked_accounts:link?.distinct??0,
    text_only_positive:p.pc_source?.text_only_rows??null,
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
