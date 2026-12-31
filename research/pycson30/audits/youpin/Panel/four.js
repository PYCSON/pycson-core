'use strict';
// Only extension pages share the channel. There are no automatic page loads or network requests.
const Four=(()=>{
  function evaluate(items,begin){
    const result={format:'uu_pc_four_1',begin,items,status:'incomplete',verified_buyers:0,
      eligible_windows:0,locked:false,ev:null};
    const fail=status=>({...result,status});
    if(items.length!==4||items.some((r,i)=>r?.product!==i||r.times?.length!==2))return result;
    const all=items.flatMap(r=>r.times);
    if(all.some(t=>!t||![t.origin,t.start,t.end,t.date,t.at].every(Number.isSafeInteger)||
       t.origin<=begin||t.origin>t.start||t.start>t.end||t.end>t.at||t.at-t.end>3000||
       t.date%1000!==0))return fail('unbound');
    const first=items.map(r=>r.times[0]),second=items.map(r=>r.times[1]);
    result.span_ms=Math.max(...second.map(t=>t.at))-Math.min(...first.map(t=>t.origin));
    result.gap_ms=Math.min(...second.map(t=>t.origin))-Math.max(...first.map(t=>t.at));
    if(result.gap_ms<=0)return fail('mixed_rounds');
    if(result.span_ms>30000)return fail('outside_30s');
    if(Math.min(...second.map(t=>t.date))<=Math.max(...first.map(t=>t.date)))return fail('date_not_separated');
    if(Math.max(-5000,...all.map(t=>t.date-t.end))>Math.min(5000,...all.map(t=>t.date+999-t.start)))
      return fail('clock_conflict');
    if(items.some(r=>!r.stats?.display_matched||!r.stats.five_ranges))return fail('missing_display_join');
    const bands=k=>UU.overlap(items.map(r=>({ranges:r.stats.five_ranges})),k);
    result.grouped=bands('grouped');result.unique=bands('unique');
    result.status=result.unique.length?'unique_range_candidates':result.grouped.length?
      'grouped_only':'no_common_numeric_support';
    return result;
  }

  function digest(product,record){
    return {product,reason:record.reason,times:record.pages.map(p=>({
      ...p.clock,origin:p.table?.document_start??null,at:p.table?.at??null
    })),rows:record.pages.map(p=>p.rows),stats:record.pair?.pc_surplus??null};
  }

  function attach(el,free){
    const trigger=el('joint'),save=el('bundle'),label=el('progress');
    if(typeof BroadcastChannel==='undefined'){trigger.disabled=true;return null}
    const bus=new BroadcastChannel('pycson-pc-four-1');
    let leader=false,session=null,product,begin,ended=false,output;
    const slots=new Map(),firsts=new Set(),reports=new Map();
    const report=s=>{label.textContent=s};
    function end(reason){
      if(ended)return;
      ended=true;bus.close();trigger.disabled=true;
      if(!session)return;
      if(!leader){report('本页结束，请在发起页查看联查结果。');return}
      output=reason?{format:'uu_pc_four_1',begin,status:reason,items:[...reports.values()],
        verified_buyers:0,eligible_windows:0,locked:false,ev:null}:
        evaluate([0,1,2,3].map(i=>reports.get(i)),begin);
      report('联查结束 '+output.status+'，仅保存一份四品诊断。');
      save.disabled=false;
    }
    function send(kind,data){
      const msg={session,kind,product,data};
      bus.postMessage(msg);receive(msg);
    }
    function receive(m){
      if(ended||!m)return;
      if(m.kind==='start'){
        if(session)return end('session_conflict');
        if(!free())return;
        session=m.session;begin=m.begin;product=Number(el('product').value);
        trigger.disabled=el('product').disabled=true;
        setTimeout(()=>end('incomplete'),120000);
        if(!leader)report('已加入。只在发起页面查看进度与保存。');
        send('join');return;
      }
      if(!leader||!session||session!==m.session||![0,1,2,3].includes(m.product))return;
      const i=m.product;
      if(m.kind==='join'){
        if(slots.has(i))return end('duplicate_product');
        slots.set(i,true);
      }else if(m.kind==='first'){
        firsts.add(i);
      }else if(m.kind==='done'){
        if(reports.has(i))return end('duplicate_read');
        reports.set(i,m.data);
        if(m.data.reason!=='two_reads')return end('read_failed');
      }
      if(slots.size===4&&reports.size===4)return end();
      report('联查 '+slots.size+'/4，首遍 '+firsts.size+'/4，复读 '+reports.size+'/4。'+
        (slots.size<4?'未齐，请勿开始。':reports.size?'正在汇总，请勿再次刷新。':firsts.size===4?'四页首遍结束，仅再刷新一遍。':'等四页首遍完成。'));
    }
    bus.onmessage=e=>receive(e.data);
    trigger.onclick=()=>{
      if(!free()||session||ended)return;
      leader=true;
      const msg={kind:'start',session:crypto.randomUUID(),begin:Date.now()};
      bus.postMessage(msg);receive(msg);
    };
    save.onclick=()=>{
      if(!output)return;
      const a=document.createElement('a');
      a.download='uu_pc_four_'+begin+'.json';
      a.href=URL.createObjectURL(new Blob([JSON.stringify(output,null,2)],{type:'application/json'}));
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    };
    return {seal(){trigger.disabled=true},first(){if(session&&!ended)send('first')},
      finish(record){
        trigger.disabled=true;
        if(!session)return end('single');
        if(!ended)send('done',digest(product,record));
        if(!leader)end('sent');
      }};
  }
  return {evaluate,digest,attach};
})();
