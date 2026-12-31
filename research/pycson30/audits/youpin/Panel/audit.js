'use strict';
const UU=(()=>{
// Endpoints and field spellings below are proposed recognizers, not a native API contract.
const names=['Glock-18 | Gold Toof','M4A1-S | Vaporwave','AWP | Wildfire','FAMAS | Commemoration'].map(n=>'StatTrak™ '+n+' (Field-Tested)');
const scale=1000000000, g=500000;
const map=[[0,730496000],[0,597321000],[10000000,690000000],[0,500000000]];
const cmp=([p,q],[r,s])=>Number(BigInt(p)*BigInt(s)-BigInt(q)*BigInt(r));
const max=(a,b)=>cmp(a,b)>0?a:b,min=(a,b)=>cmp(a,b)<0?a:b;
const base=map.reduce(([l,h],[a,b])=>[max(l,[150000000+g-a,b]),min(h,[380000000-g-a,b])],[[0,1],[1,1]]);
function band(i,l,h){
 const [a,b]=map[i];
 const x=max(base[0],[l+g-a,b]),y=min(base[1],[h-g-a,b]);
 return cmp(x,y)<0?[x,y]:null
}
function fixed(x,n){
 if(!['number','string'].includes(typeof x))return null;
 const m=/^(0|[1-9]\d{0,8})(?:\.(\d+))?$/.exec(String(x));
 if(!m||(m[2]||'').length>n)return null;
 const v=Number(m[1]+(m[2]||'').padEnd(n,'0'));
 return Number.isSafeInteger(v)?v:null
}
function key(v){
 if(typeof v==='number'&&Number.isSafeInteger(v)&&v>0)return String(v);
 if(typeof v==='string'&&/^[1-9]\d{0,24}$/.test(v))return v;
 return null
}
function parse(s){
 return JSON.parse(s,(k,v,c)=>typeof v==='number'&&!Number.isSafeInteger(v)&&/^[1-9]\d{15,24}$/.test(c?.source)?c.source:v)
}
const obj=v=>v&&typeof v==='object'&&!Array.isArray(v);
const own=(o,k)=>obj(o)&&Object.hasOwn(o,k);
const paths=['buyerId','buyerUserId','BuyerId','buyer_id','buyer.userId','buyer.id'];
const get=(o,k)=>k.split('.').reduce((a,p)=>own(a,p)?a[p]:undefined,o);
const fields=['id','orderId','orderNo','marketHashName','market_hash_name','price','remainingQuantity','remainingCount','quantity','filledQuantity','status','conditions','buyer','userId','by',...paths.filter(p=>!p.includes('.'))];
function kind(v){
 if(v===undefined)return 'missing';
 if(v===null)return 'null';
 if(typeof v==='string'&&!v.trim())return 'blank';
 return key(v)?'code':'abnormal'
}
function one(r,keys){
 const present=keys.filter(k=>own(r,k));
 return present.length===1?r[present[0]]:undefined
}
function qty(r){
 const v=one(r,['remainingCount','remainingQuantity']);
 if(!own(r,'remainingCount')&&!own(r,'remainingQuantity'))return own(r,'quantity')?'total_only':'missing';
 if(!Number.isSafeInteger(v)||v<0||v>999)return 'invalid';
 if(own(r,'quantity')&&(!Number.isSafeInteger(r.quantity)||r.quantity<v||r.quantity>999))return 'inconsistent';
 if(own(r,'filledQuantity')&&(!Number.isSafeInteger(r.filledQuantity)||r.filledQuantity<0||r.filledQuantity+v!==r.quantity))return 'inconsistent';
 return v?'positive_field':'zero'
}
function condition(i,v){
 if(v===undefined)return ['missing'];
 if(v===null)return ['null_unverified'];
 if(!obj(v))return ['unsupported'];
 const keys=Object.keys(v).sort().join('|');
 if(!keys)return ['empty'];
 if(keys!=='max_float|min_float'&&keys!=='maxFloat|minFloat')return ['other'];
 const l=fixed(v.min_float??v.minFloat,9),h=fixed(v.max_float??v.maxFloat,9);
 if(l===null||h===null||l>=h||h>scale)return ['invalid'];
 if(i===null)return ['unknown_product'];
 const b=band(i,l,h);
 return b?['wear',b]:['impossible']
}
const inc=(o,k)=>{o[k]=(o[k]||0)+1};
const privateRows=new WeakMap();
function inspect(body){
 if(body?.success===false||body?.error)throw Error('response');
 const d=one(body,['data','Data']);
 const rows=Array.isArray(body)?body:Array.isArray(d)?d:one(d,['list','List','items','records','buy_orders']);
 if(!Array.isArray(rows)||!rows.length||rows.length>200||rows.some(r=>!obj(r)))throw Error('shape');
 const ts=new Set(rows.map(r=>one(r,['marketHashName','market_hash_name'])));
 if([...ts].some(t=>t!==undefined&&!names.includes(t))||ts.size>1)throw Error('product');
 const product=ts.has(undefined)?null:names.indexOf([...ts][0]);
 const report={product,rows:rows.length,account_shapes:{},quantities:{},terms:{},unresolved_fields:0,
   candidate_counts:{},duplicate_rows:0,distinct_order_keys:0,confirmed_buyers:0};
 const ids=rows.map(r=>key(one(r,['orderId','orderNo','id']))),freq=new Map();
 for(const x of ids)if(x)freq.set(x,(freq.get(x)||0)+1);
 report.distinct_order_keys=freq.size;
 const working={},tracked=new Map();
 for(const path of paths){
   working[path]={before:new Set(),after:new Set(),entries:[]};
   report.account_shapes[path]={}
 }
 rows.forEach((r,j)=>{
   const id=ids[j],q=qty(r),[term,span]=condition(product,r.conditions);
   const unknown=Object.keys(r).some(k=>!fields.includes(k))||
     (own(r,'buyer')&&(!obj(r.buyer)||Object.keys(r.buyer).some(k=>!['id','userId'].includes(k))));
   if(unknown)report.unresolved_fields++;
   if(freq.get(id)>1)report.duplicate_rows++;
   inc(report.quantities,q);inc(report.terms,term);
   for(const path of [...paths,'userId','by']){
     const v=get(r,path),code=key(v),w=working[path];
     inc(report.account_shapes[path]??={},code&&freq.has(code)?'order_echo':kind(v));
     if(!w||!code||freq.has(code))continue;
     w.before.add(code);
     if(!id||freq.get(id)!==1)continue;
     const link=tracked.get(id)??{accounts:{},terms:null};
     link.accounts[path]=code;tracked.set(id,link);
     if(!unknown&&span&&q==='positive_field'&&fixed(r.price,2)>0&&r.status==='active'){
       w.after.add(code);w.entries.push({code,span});
     link.terms=JSON.stringify([fixed(r.price,2),r.conditions,r.remainingCount,r.remainingQuantity,r.filledQuantity,r.quantity,r.status])
     }
   }
 });
 const ranges={};
 for(const [p,w] of Object.entries(working)){
   report.candidate_counts[p]={raw:w.before.size,screened:w.after.size};
   ranges[p]=sweep(w.entries)
 }
 privateRows.set(report,tracked);
 return {report,ranges}
}
// Never join aliases from different fields. Merge overlapping orders by candidate per point.
function sweep(entries){
 const pts=entries.flatMap(e=>e.span).sort(cmp);
 const out=[];
 for(let j=1;j<pts.length;j++){
   const x=pts[j-1],y=pts[j];if(cmp(x,y)>=0)continue;
   const users=new Set(entries.filter(({span:[l,h]})=>cmp(l,x)<=0&&cmp(x,h)<0).map(e=>e.code));
   if(users.size<5)continue;
   if(out.length&&cmp(out.at(-1)[1],x)===0)out.at(-1)[1]=y;
   else out.push([x,y])
 }
 return out
}
function overlap(pages,path){
 let spans=[base];
 for(const p of pages){
   const next=[];
   for(const [l,h] of spans)for(const [a,b] of p.ranges[path]){
     const x=max(a,l),y=min(b,h);
     if(cmp(x,y)<0)next.push([x,y])
   }
   spans=next
 }
 return spans
}
function compare(a,b){
 const x=a.clock,y=b.clock,A=privateRows.get(a.report),B=privateRows.get(b.report);
 if(!x||!y||!A||!B||a.report.product===null||a.report.product!==b.report.product||
   y.start<=x.end||y.date<=x.date||y.end-x.start>30000||
   Math.max(-5000,x.date-x.end,y.date-y.end)>Math.min(5000,x.date+999-x.start,y.date+999-y.start))return null;
 const result={matched_keys:0,changed_terms:0,changed_codes:{},raw_repeats:{},unchanged_candidates:{},verified_buyers:0};
 const sets={},raw={};
 for(const [id,u] of A){
   const v=B.get(id);if(!v)continue;
   result.matched_keys++;
   if(u.terms!==v.terms)result.changed_terms++;
   for(const path of paths){
     const p=u.accounts[path],q=v.accounts[path];
     if(!p||!q)continue;
     if(p!==q)inc(result.changed_codes,path);
     else{
       (raw[path]??=new Set()).add(p);
       if(u.terms!==null&&u.terms===v.terms)(sets[path]??=new Set()).add(p)
     }
   }
 }
 for(const [k,v] of Object.entries(raw))result.raw_repeats[k]=v.size;
 for(const [k,v] of Object.entries(sets))result.unchanged_candidates[k]=v.size;
 return result
}
function forget(p){privateRows.delete(p.report)}
function combine(pages){
 const result={confirmed_buyers:0,eligible_windows:0,locked:false,ev:null,common_by_path:{},status:'incomplete'};
 if(pages.length!==4||pages.map(p=>p.report.product).sort().join(',')!=='0,1,2,3')return result;
 const c=pages.map(p=>p.clock);
 if(c.some(x=>!x))return {...result,status:'no_clock'};
 const span=Math.max(...c.map(x=>x.end))-Math.min(...c.map(x=>x.start));
 if(span>30000)return {...result,status:'outside_30s'};
 if(Math.max(-5000,...c.map(x=>x.date-x.end))>Math.min(5000,...c.map(x=>x.date+999-x.start)))return {...result,status:'clock_conflict'};
 for(const k of paths)result.common_by_path[k]=overlap(pages,k);
 return {...result,status:'four_response_diagnostic',span_ms:span}
}
function stamp(r,now,start){
 const a=Date.parse(r.startedDateTime),b=a+Math.ceil(r.time);
 const hdr=k=>r.response.headers.filter(h=>h.name.toLowerCase()===k).map(h=>h.value);
 const d=hdr('date'),t=Date.parse(d[0]),age=hdr('age');
 if(!Number.isFinite(a)||a<start||!Number.isFinite(r.time)||r.time<0||b>now+50||now-b>2000||b-a>30000||
    d.length!==1||!Number.isFinite(t)||new Date(t).toUTCString()!==d[0]||t<a-5999||t>b+5000||
    age.length>1||age.some(x=>x!=='0')||[r,r.response].some(x=>x._fromCache||x._fromDiskCache||x._fromServiceWorker||x._fetchedViaServiceWorker||x._responseCacheStorageCacheName||x._serviceWorkerResponseSource))return null;
 return {start:a,end:b,date:t}
}
function route(r){
 const q=r?.request;
 if(!['GET','POST'].includes(q?.method)||typeof q.url!=='string'||q.url.length>512)return false;
 // Only public list-shaped paths. No request bodies, query values, headers or identifiers exported.
 return /^https:\/\/(?:api|www)\.youpin898\.com\/api\/(?:(?:market|commodity|goods|v[1-9]|homepage|es|template|csgo|public|order)\/){0,5}(?:get)?(?:purchase(?:order)?|buyorder|wantedorder)\/?(?:paged?|page)?list(?:\?(?:templateId|pageIndex|pageSize|pageNum)=\d+(?:&(?:templateId|pageIndex|pageSize|pageNum)=\d+)*)?$/i.test(q.url)
 && !/(?:my|private|account|user|profile|member|wallet|own|seller|buyer|tradehistory|personal|mine|auth|inventory|customer)/i.test(q.url)
}
return {combine,compare,forget,stamp,route,inspect,parse,base,band,cmp,names,paths,fixed,sweep,overlap}
})();
if(typeof module==='object')module.exports=UU;
