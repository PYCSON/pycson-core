// Runs only in an isolated offline about:blank context. Never load this into a market page.
const batch=[[],[],[],[]];
function accept({i,request,body,clock,table,at,begin}){
  clock.startedDateTime=new Date(clock.startedDateTime).toISOString();
  const binding=PC.bind({request});
  if(binding.product!==i)throw Error('binding');
  const stamp=UU.stamp(clock,at,begin);
  const p=PC.read(UU.parse(body),binding,stamp,true);
  const pages=batch[i];
  PC.align(p,table,at,pages[0]?.table?.at??begin);
  // A filtered page may diagnose the source but may never complete a pair.
  if(binding.custom)PC.forget(p);
  else pages.push(p);
  const link=p.links.find(x=>x.order==='purchaseNo'&&x.buyer==='userId');
  return {rows:p.rows,clock:!!stamp,match:p.table?.status,positive:p.pc_source?.positive_rows,
    tie_matched_rows:p.table?.tie_matched_rows??null,
    filtered_or_extra:binding.custom,order:p.shapes.purchaseNo,
    linked_rows:link?.linked_rows??0,linked_accounts:link?.distinct??0,
    text_only_positive:p.pc_source?.text_only_rows??null,
    reconciled_positive:p.pc_source?.reconciled_rows??null,
    user:p.shapes.userId,wear:p.wear,quantity:p.quantity};
}
function finishBatch({begin,targets}){
  const items=batch.map((pages,i)=>{
    if(pages.length!==2)throw Error('reads');
    const pair=PC.compare(...pages,targets);
    const r=Four.digest(i,{reason:'two_reads',pages,pair});
    pages.forEach(PC.forget);
    return r;
  });
  const result=Four.evaluate(items,begin);
  const counts=items.map(item=>item.stats?.whole_band);
  for(const item of items)if(item.stats)delete item.stats.whole_band;
  if(result.unique&&targets&&counts.every(Boolean)){
    // Transient local handoff only. Python removes this before constructing any output.
    const ladders=key=>targets.map((_,j)=>{
      const rows=counts.map(x=>x[key][j]);
      return rows.every(Boolean)?rows:null;
    });
    result.pendingRanks=ladders('ranks');
    result.pendingGroups=ladders('group_ranks');
    result.pendingTies=ladders('tie_ranks');
    result.pendingSensitivity=ladders('sensitivity');
    result.ten={};
    for(const mode of ['unique','grouped','with_ties','with_decrease']){
      const depths=targets.map((_,j)=>counts.map(row=>row[mode][j]));
      result.ten[mode]={
        product_support:[0,1,2,3].map(i=>depths.filter(r=>r[i]>=5).length),
        joint_support:depths.filter(r=>r.every(n=>n>=5)).length,
        best_min_depth:depths.reduce((n,r)=>Math.max(n,Math.min(...r)),0)
      };
    }
  }
  return result;
}
