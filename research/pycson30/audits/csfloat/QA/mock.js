window.chrome ||= {};
let cb=null;
window.bodyReads=0;
window.chrome.devtools={network:{onRequestFinished:{
  addListener(f){cb=f},removeListener(f){if(cb===f)cb=null}
}}};
const base=1800000000000;
let now=base;
Date.now=()=>now;
window.emit=({ms=1000,id='8796543',path,method='GET',status=200,cache=false,other=false,
  type='application/json',noOrder=false,skew=0,missing=false,extra=false}={})=>{
  if(!cb)throw Error('already stopped');
  now=base+ms+125;
  const rows=Array.from({length:5},(_,i)=>({
    market_hash_name:'StatTrak™ '+(other?'AWP | Wildfire':'Glock-18 | Gold Toof')+' (Field-Tested)',
    qty:2,price:152436,buyer_id:'maskedsecret'+(i%4),hybrid_properties:null,
    ...(extra?{privateName:'sensitive'}:{}),
    ...(missing?{}:{bought_item_count:0}),...(noOrder?{}:{id:'ordersecret'+i})
  }));
  cb({request:{url:'https://csfloat.com/api/v1/'+(path||('listings/'+id+'/buy-orders')),method},
      startedDateTime:new Date(base+ms).toISOString(),time:100,_fromCache:cache,
      response:{status,content:{mimeType:type},headers:[{name:'Date',value:new Date(base+ms+skew).toUTCString()}]},
      getContent(f){window.bodyReads++;f(JSON.stringify(rows),'')}});
};
