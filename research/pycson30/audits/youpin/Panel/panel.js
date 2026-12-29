'use strict';
(()=>{
 const el=id=>document.getElementById(id),net=chrome.devtools.network.onRequestFinished;
 const start=Date.now(),channel=new BroadcastChannel('pycson-uu-view-local-1');
 const pages=[],seen=new Set(),counts={matches:0,unsupported:0,unbound:0,duplicates:0};
 const localFirst=new Map(),repeat={};
 let busy=false,closed=false,reason=null,unbound=null;
 const timer=setTimeout(()=>finish('timeout',false),120000);
 function data(){return {format:'uu_fields_local_1',counts,unbound,pages,repeat,reason,diagnostic:UU.combine(pages)}}
 function render(){
   el('status').textContent=(closed?'已停止':'等待求购列表')+'  '+pages.length+'/4\n'+JSON.stringify(data(),null,2)
 }
 function finish(why,notify=true){
   if(closed)return;
   reason=why;closed=true;clearTimeout(timer);
   net.removeListener(receive);
   for(const p of localFirst.values())UU.forget(p);localFirst.clear();
   if(notify)channel.postMessage({stop:true});
   channel.close();
   el('stop').disabled=true;el('save').disabled=false;render()
 }
 function add(p,local){
   if(closed)return;
   if(p.report.product===null){counts.unbound++;unbound??=p.report;render();return}
   const i=p.report.product;
   if(seen.has(i)){
     counts.duplicates++;
     if(local&&localFirst.has(i)&&!repeat[i]){
       const v=UU.compare(localFirst.get(i),p);
       if(v){repeat[i]=v;channel.postMessage({comparison:v,index:i})}
     }
     render();return
   }
   if(local)localFirst.set(i,p);
   seen.add(p.report.product);pages.push(p);
   if(local)channel.postMessage({sample:p});
   render();
   // First observations are fixed. Wait for possible same-tab repeat checks.
 }
 channel.onmessage=({data:x})=>{
   if(closed)return;
   if(x.stop)return finish('peer_stop',false);
   if(x.sample)add(x.sample,false);
   if(x.comparison&&seen.has(x.index)&&!localFirst.has(x.index)){repeat[x.index]??=x.comparison;render()}
 };
 function receive(r){
   if(closed||!UU.route(r))return;
   counts.matches++;
   const h=r.response;
   if(h?.status!==200||!/^application\/json(?:;|$)/i.test(h?.content?.mimeType||''))return finish('access_or_format');
   if(busy)return finish('overlap_unresolved');
   if(Date.now()>=start+120000)return finish('timeout');
   if(h.content.size>524288)return finish('size');
   let clock=null;
   try{clock=UU.stamp(r,Date.now(),start)}catch{}
   busy=true;
   r.getContent((s,encoding)=>{
     busy=false;
     if(closed)return;
     if(Date.now()>=start+120000)return finish('timeout');
     if(encoding||typeof s!=='string'||s.length>524288)return finish('encoding_size');
     let p;
     try{
       const obj=UU.parse(s);
       if(obj?.success===false||obj?.error||[401,403,429].includes(Number(obj?.code)))return finish('error');
       p={...UU.inspect(obj),clock}
     }catch{counts.unsupported++;render();return}
     add(p,true)
   })
 }
 el('stop').onclick=()=>finish('manual');
 el('save').onclick=()=>{
   if(!closed)return;
   const a=document.createElement('a');
   a.download='uu_fields_'+start+'.json';
   a.href=URL.createObjectURL(new Blob([JSON.stringify(data(),null,2)],{type:'application/json'}));
   a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 };
 net.addListener(receive);render()
})();
