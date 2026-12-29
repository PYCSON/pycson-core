'use strict';
(()=>{
  const bus=chrome.devtools.network.onRequestFinished;
  const el=id=>document.getElementById(id);
  const start=Date.now(), report={
    format:'pycson_cf_fields_1', samples:[], comparison:null,
    eligible_windows:0, confirmed_buyers:0, net_ev:null, end_reason:null
  };
  let stopped=false,busy=false,first=null;
  let timer=setTimeout(()=>finish('timeout'),120000);
  function finish(reason){
    if(stopped)return;
    stopped=true;
    bus.removeListener(onEvent);
    clearTimeout(timer);
    first=null;
    report.end_reason=reason;
    el('stop').disabled=true;
    el('save').disabled=!report.samples.length;
    el('status').textContent='已停止。仅统计字段，未确认买家。\n'+JSON.stringify(report,null,2)
  }
  function onEvent(r){
    if(stopped)return;
    const route=FloatView.route(r);
    if(!route)return;
    if(r.response?.status!==200||!/^application\/json(?:;|$)/i.test(r.response?.content?.mimeType||''))return finish('access_or_format');
    if(busy)return;
    if(Date.now()-start>=120000)return finish('timeout');
    let stamp;
    try{stamp=FloatView.timing(r,Date.now(),start)}catch{return finish('clock_format')}
    const same=first&&first.route.id===route.id;
    if(first){
      if(!stamp||stamp.start_ms<=first.stamp.end_ms||stamp.date_ms<=first.stamp.date_ms)return;
      if(!FloatView.clocksAgree(first.stamp,stamp))return finish('clock_disagreement');
      if(stamp.end_ms-first.stamp.start_ms>30000)return finish('outside_30s');
      if((same&&route.limit!==first.route.limit)||(!same&&first.view.stats.product===null))return
    }
    if(r.response.content.size>524288)return finish('oversize');
    busy=true;
    r.getContent((content,encoding)=>{
      busy=false;
      if(stopped)return;
      if(Date.now()-start>=120000)return finish('timeout');
      if(encoding||typeof content!=='string'||content.length>524288)return finish('unsupported_body');
      let view;
      try{view=FloatView.inspect(JSON.parse(content),route.id)}catch{return finish('schema_or_out_of_scope')}
      if(first&&!same&&view.stats.product===null)return finish('unknown_product');
      report.samples.push({clock:stamp,...view.stats});
      if(first){
        const old=first.view;
        const relation=same?'same_listing':old.stats.product===view.stats.product?'another_listing':'another_product';
        const overlap=[...old.orderKeys].filter(x=>view.orderKeys.has(x)).length;
        report.comparison={relation,order_key_overlap:overlap,repeat:same?FloatView.compare(old,view):null};
        return finish('paired')
      }
      if(!stamp||!view.orderKeys.size)return finish('structure_only');
      first={stamp,view,route};
      el('status').textContent='已收到首份。30 秒内如有新的合规响应，将自动比较。\n'+JSON.stringify(view.stats,null,2);
      clearTimeout(timer);
      timer=setTimeout(()=>finish('single'),Math.max(0,Math.min(start+120000,stamp.start_ms+30000)-Date.now()))
    })
  }
  el('save').onclick=()=>{
    if(!stopped||!report.samples.length)return;
    const a=document.createElement('a');
    a.download='cf_fields_'+start+'.json';
    a.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  };
  el('stop').onclick=()=>finish('manual');
  bus.addListener(onEvent)
})();
