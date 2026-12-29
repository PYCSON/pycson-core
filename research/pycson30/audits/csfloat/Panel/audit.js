'use strict';
const FloatView=(()=>{
const target=['Glock-18 | Gold Toof','M4A1-S | Vaporwave','AWP | Wildfire','FAMAS | Commemoration'].map(n=>'StatTrak™ '+n+' (Field-Tested)');
const direct=['buyer_id','buyer_steam_id','buyer.id','buyer.steam_id','buyer.user_id','buyer.steam_id_64'];
const ambiguous=['user_id','steam_id','by','owner_id','seller_id'];
const known=['id','order_id','created_at','updated_at','expires_at','market_hash_name','qty','price','bought_item_count','quantity','expression','hybrid_properties','buyer','remaining_quantity','remaining_qty','status','active',...direct,...ambiguous];
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const has=(o,k)=>obj(o)&&Object.hasOwn(o,k);
const integer=n=>Number.isSafeInteger(n)&&n>=0;
function get(o,path){
  for(const k of path.split('.')){if(!has(o,k))return undefined;o=o[k]}
  return o
}
function key(x){
  if(integer(x)&&x>0)return String(x);
  if(typeof x!=='string'||!/^[a-zA-Z0-9_-]{1,96}$/.test(x)||/^(?:0+|null|none|unknown|guest|hidden|anonymous|undefined|redacted|[-_]+)$/i.test(x))return null;
  return /^\d+$/.test(x)?x.replace(/^0+/,''):x
}
function shape(x,path){
  if(!direct.includes(path)&&!ambiguous.includes(path)&&!['id','order_id'].includes(path)){
    if(obj(x))return 'object';
    if(Array.isArray(x))return 'array';
    if(typeof x==='string'&&x.trim())return 'nonempty_string';
    if(typeof x==='boolean')return 'boolean';
    if(integer(x))return x?'positive':'zero'
  }
  if(x===undefined)return 'missing';
  if(x===null)return 'null';
  if(typeof x==='string'&&!x.trim())return 'blank';
  if(typeof x==='number'&&!Number.isSafeInteger(x))return 'unsafe_number';
  return key(x)?'present':'invalid'
}
function inspect(body,listing){
  let rows=Array.isArray(body)?body:has(body,'data')?body.data:has(body,'orders')?body.orders:null;
  if((has(body,'data')&&has(body,'orders'))||!Array.isArray(rows)||rows.length>200||rows.some(x=>!obj(x))||body?.success===false||has(body,'error'))throw Error('schema');
  const titles=new Set(rows.filter(r=>has(r,'market_hash_name')).map(r=>r.market_hash_name));
  if(titles.size>1||(titles.size&&!target.includes([...titles][0])))throw Error('title');
  const product=titles.size&&rows.every(r=>has(r,'market_hash_name'))?target.indexOf([...titles][0]):null;
  const stats={product,rows:rows.length,fields:{},other_field_rows:0,quantity:{},conditions:{},condition_keys:{},bid_price_rows:0,
    buyer_candidates:{},confirmed_buyers:0,confirmed_remaining:null};
  const count=(o,k)=>o[k]=(o[k]||0)+1;
  const orders=new Map(),orderKeys=new Set(),identity=new Map();
  const ids=rows.map(r=>key(r.id)??key(r.order_id));
  const ambiguousID=rows.some(r=>has(r,'id')&&has(r,'order_id')&&key(r.id)!==key(r.order_id));
  const usedIDs=new Set([...ids,listing]);
  const freq=new Map();
  for(const id of ids)if(id)freq.set(id,1+(freq.get(id)||0));
  const candidates=Object.fromEntries(direct.map(k=>[k,new Set()]));
  rows.forEach((r,i)=>{
    const id=ids[i];
    const extra=Object.keys(r).some(k=>k.includes('.')||!known.includes(k))||(obj(r.buyer)&&Object.keys(r.buyer).some(k=>!direct.includes('buyer.'+k)));
    for(const path of known){
      const v=get(r,path);
      if(v!==undefined)count(stats.fields[path]??={},shape(v,path))
    }
    if(extra)stats.other_field_rows++;
    const hp=r.hybrid_properties;
    if(obj(hp)){
      const features=['min_float','max_float','paint_index','paint_seeds','applied_stickers','applied_keychains','min_keychain_pattern','max_keychain_pattern'];
      for(const f of features)if(has(hp,f))count(stats.condition_keys,f);
      if(Object.keys(hp).some(k=>!features.includes(k)))count(stats.condition_keys,'other_rows')
    }
    const term=has(r,'expression')&&r.expression!==null?'expression':
      !has(r,'hybrid_properties')?'unreported':hp===null?'null':obj(hp)&&Object.keys(hp).length?'restricted_or_unknown':'ambiguous';
    count(stats.conditions,term);
    const price=integer(r.price)&&r.price>0;
    if(price)stats.bid_price_rows++;
    const q=r.qty,b=r.bought_item_count;
    const qty=!has(r,'qty')?'missing':!integer(q)?'invalid':!q?'zero':!has(r,'bought_item_count')?'qty_only':
       !integer(b)||b>q?'inconsistent':b===q?'possibly_spent':'positive_if_total';
    count(stats.quantity,qty);
    const rec={};
    for(const path of direct){
      const v=key(get(r,path));
      if(!v)continue;
      if(usedIDs.has(v)){count(stats,'identifier_echoes');continue}
      candidates[path].add(v);
      rec[path]=v
    }
    if(!ambiguousID&&id&&id!==listing)orderKeys.add(id);
    if(orderKeys.has(id)&&freq.get(id)===1)identity.set(id,rec);
    if(identity.has(id)&&price&&qty==='positive_if_total'&&product!==null&&term==='null'&&!has(r,'expression')
       &&!extra&&(!has(r,'active')||r.active===true)&&!has(r,'status')&&!has(r,'expires_at')
       &&!has(r,'remaining_quantity')&&!has(r,'remaining_qty')&&!has(r,'quantity')){
      orders.set(id,{values:rec,terms:JSON.stringify([product,r.price,q,b])})
    }
  });
  for(const [path,values] of Object.entries(candidates))if(values.size)stats.buyer_candidates[path]=values.size;
  for(const path of [...direct,'id','qty','bought_item_count']){
    const c=stats.fields[path]??={};
    const missing=rows.length-Object.values(c).reduce((a,b)=>a+b,0);
    if(missing)c.missing=missing
  }
  stats.duplicate_order_ids=[...freq.values()].filter(n=>n>1).length;
  stats.pairable_orders=orders.size;
  stats.distinct_order_keys=orderKeys.size;
  stats.after_filters={};
  for(const path of direct){
    const codes=new Set([...orders.values()].map(x=>x.values[path]).filter(Boolean));
    if(codes.size)stats.after_filters[path]=codes.size
  }
  return {stats,orders,orderKeys,identity}
}
function compare(a,b){
  const raw={},same={},changed={};
  for(const [id,x] of a.identity){
    const y=b.identity.get(id);
    if(!y)continue;
    for(const path of direct){
      if(!x[path]||!y[path])continue;
      if(x[path]===y[path])(raw[path]??=new Set()).add(x[path]);
      else changed[path]=(changed[path]||0)+1
    }
  }
  let matches=0;
  for(const [id,u] of a.orders){
    const v=b.orders.get(id);
    if(!v||u.terms!==v.terms)continue;
    matches++;
    for(const path of direct){
      const x=u.values[path],y=v.values[path];
      if(!x||!y)continue;
      if(x===y)(same[path]??=new Set()).add(x);
    }
  }
  return {raw_repeats:Object.fromEntries(Object.entries(raw).map(([k,v])=>[k,v.size])),same_order_terms:matches,repeat_candidate_counts:Object.fromEntries(Object.entries(same).map(([k,v])=>[k,v.size])),changed,verified_buyers:0}
}
function route(o){
  if(o?.request?.method!=='GET'||typeof o.request.url!=='string'||/[\r\n]/.test(o.request.url))return null;
  const m=/^https:\/\/csfloat\.com\/api\/v1\/listings\/([1-9][0-9]{0,24})\/buy-orders(?:\?limit=([1-9]\d{0,2}))?$/.exec(o.request.url);
  return m&&Number(m[2]||10)<=200?{id:m[1],limit:Number(m[2]||10)}:null
}
function timing(o,now,start){
  const a=Date.parse(o.startedDateTime),b=a+Math.ceil(o.time);
  const header=k=>(o.response.headers||[]).filter(x=>x.name.toLowerCase()===k).map(x=>x.value);
  const dates=header('date'),ages=header('age'),d=Date.parse(dates[0]);
  if(![a,b,start,now].every(Number.isFinite)||a<start||!Number.isFinite(o.time)||o.time<0||b>now+50||now-b>2000||
     dates.length!==1||!Number.isFinite(d)||d%1000!==0||new Date(d).toUTCString()!==dates[0]||d<a-6000||d>b+5000||
     ages.length>1||ages.some(x=>x!=='0')||o._fromCache||o._fromServiceWorker||o._fromDiskCache||o.response._fromCache||o.response._fromDiskCache||o.response._fromServiceWorker)return null;
  return {start_ms:a,end_ms:b,date_ms:d}
}
function clocksAgree(a,b){
  // HTTP Date rounds down to whole seconds. Both must allow a common skew.
  const lo=Math.max(-5000,a.date_ms-a.end_ms,b.date_ms-b.end_ms);
  const hi=Math.min(5000,a.date_ms+999-a.start_ms,b.date_ms+999-b.start_ms);
  return lo<=hi
}
return {inspect,compare,route,timing,clocksAgree}
})();
if(typeof module==='object')module.exports=FloatView;
