'use strict';
(()=>{
  const el=id=>document.getElementById(id), net=chrome.devtools.network.onRequestFinished;
  const begin=Date.now(), pages=[];
  const record={format:'uu_pc_pair_3',pages,reason:null,verified_buyers:0,eligible_windows:0,locked:false,ev:null};
  let busy=false,done=false;
  const team=el('joint')?Four.attach(el,()=>!done&&!busy&&!pages.length):null;
  const show=()=>el('status').textContent=(done?'已停止':'等候求购页')+' '+pages.length+'/2\n'+JSON.stringify(record,null,2);
  const timer=setTimeout(()=>stop('timeout'),120000);
  function stop(reason){
    if(done)return;
    done=true;record.reason=reason;
    clearTimeout(timer);net.removeListener(receive);
    pages.forEach(PC.forget);
    if(team)team.finish(record);
    el('product').disabled=el('stop').disabled=true;
    el('save').disabled=false;show();
  }
  function receive(r){
    if(done||!PC.route(r))return;
    if(busy)return stop('overlap');
    const h=r.response;
    if(h?.status!==200||!/^application\/json(?:;|$)/i.test(h.content?.mimeType||''))return stop('access_or_format');
    if(Date.now()>=begin+120000)return stop('timeout');
    if(h.content.size>524288)return stop('size');
    let request,clock=null;
    try{request=PC.bind(r)}catch{return stop('request_unbound')}
    if(team)team.seal();
    if(request.product!==Number(el('product').value))return stop('other_template');
    el('product').disabled=true;
    try{clock=UU.stamp(r,Date.now(),begin)}catch{}
    busy=true;
    r.getContent((text,encoding)=>{
      if(done)return;

      if(Date.now()>=begin+120000)return stop('timeout');
      if(encoding||typeof text!=='string'||text.length>524288)return stop('encoding_size');
      try{
        const page=PC.read(UU.parse(text),request,clock);
        pages.push(page);
        function finish(v){
          if(done)return;
          busy=false;
          if(Date.now()>=begin+120000)return stop('timeout');
          try{
            PC.align(page,v,Date.now(),pages[0]===page?begin:pages[0].table?.at??begin);
            if(pages.length===2){
              record.pair=PC.compare(...pages);
              return stop('two_reads');
            }
            if(team)team.first();
            show();
          }catch{stop('unsupported_or_error')}
        }
        const win=chrome.devtools.inspectedWindow;
        if(clock&&win)Display.observe(win,()=>!done,finish,request.product);
        else finish(null);
      }catch{return stop('unsupported_or_error')}
    });
  }
  el('stop').onclick=()=>stop('manual');
  el('save').onclick=()=>{
    if(!done)return;
    const a=document.createElement('a');
    a.download='uu_pc_pair_'+begin+'.json';
    a.href=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:'application/json'}));
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  };
  net.addListener(receive);show();
})();
