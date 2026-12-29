'use strict';
const BuffAudit = (() => {
  const sets = [[968397,968438,773774,773764],[968374,968415,921432,921542]];
  const groups = ['ST_Gallery_CS20','Normal_Gallery_Revolution'];
  const integer = Number.isSafeInteger;
  const positive = x => integer(x) && x>0;
  const obj = x => !!x && typeof x === 'object' && !Array.isArray(x);
  const err = code => { throw Error(code); };
  const check = (test, code) => {if(!test) err(code);};
  const ident = x => typeof x==='string' && /^[A-Za-z0-9_-]{3,80}$/.test(x) &&
    !/^(?:0+|null|none|unknown|undefined|anonymous|hidden|guest|-+|_+)$/i.test(x);
  function scope(entry) {
    if(entry.request?.method!=='GET') return;
    let u;
    try { u=new URL(entry.request.url); } catch {return;}
    if(u.origin!=='https://buff.163.com'||u.username||u.password||
       u.pathname!=='/api/market/goods/buy_order') return;
    const q = u.searchParams;
    if(q.getAll('game').length!==1 || q.get('game')!=='csgo' ||
       q.getAll('goods_id').length!==1 || q.getAll('page_num').length>1 ||
       q.has('page_num') && q.get('page_num')!=='1') return;
    const g=Number(q.get('goods_id'));
    if(String(g)===q.get('goods_id') && sets.flat().includes(g))return g;
  }
  function clock(e,now,start) {
    const a=Date.parse(e.startedDateTime),b=Math.ceil(a+e.time);
    const headers=n=>e.response.headers.filter(h=>h.name.toLowerCase()===n).map(h=>h.value);
    const dates=headers('date'),d=Date.parse(dates[0]),age=headers('age');
    check(e.response.status===200 && /^application\/json\b/i.test(e.response.content?.mimeType||''),'http_or_auth');
    check(!e._fromCache&&!e._fromServiceWorker && !e.response._fromDiskCache &&
          e.response._transferSize!==0 && e.response.bodySize!==0 &&
          (!age.length || (age.length===1&&age[0]==='0')),'cached');
    check(integer(a)&&Number.isFinite(e.time)&&e.time>=0&&e.time<=15000 &&
          a>=start && b<=now+300 && now-b<=3500,'local_clock');
    check(dates.length===1 && integer(d) && d>=a-3000 && d<=b+2000,'server_clock');
    return [a,b,d];
  }
  function fen(v){
    const m=typeof v==='string' && /^(0|[1-9]\d{0,6})(?:\.(\d{1,2})0*)?$/.exec(v);
    if(!m)return 0;
    return 100*Number(m[1])+Number((m[2]||'').padEnd(2,'0'));
  }
  // Only public order values from a small allowlist. No raw text, cookies or account numbers.
  function intField(v,cap=9999999999999){
    if(v===undefined)return ['missing',null];
    if(v===null)return ['null',null];
    if(typeof v==='string'&&!v.trim())return ['blank',null];
    if(typeof v==='string'&&/^(0|[1-9]\d{0,12})$/.test(v)&&Number(v)<=cap)return ['decimal',Number(v)];
    if(integer(v)&&v>=0&&v<=cap)return ['integer',v];
    return [Array.isArray(v)?'array':typeof v,null];
  }
  function timeField(x,now,deadline){
    const [type,n]=intField(x);
    if(n===null)return [type,'unknown','unknown'];
    if(!n)return [type,'zero','unknown'];
    const unit=n>=1000000000000?'ms':n>=1000000000&&n<10000000000?'s':'other';
    if(unit==='other')return [type,unit,'unknown'];
    const t=unit==='ms'?n:n*1000;
    const state=deadline?(t<=now?'expired':t<=now+30000?'near':'future'):(t<=now+1000?'past':'ahead');
    return [type,unit,state];
  }
  function profile(infos,named,u) {
    if(!named)return 'no_uid';
    if(!obj(infos))return infos===undefined?'map_missing':infos===null?'map_null':'map_type';
    if(!Object.hasOwn(infos,u))return 'key_missing';
    const entry=infos[u];
    if(!obj(entry))return 'entry_type';
    if(!Object.hasOwn(entry,'user_id'))return 'key_only';
    if(entry.user_id===null||entry.user_id==='')return 'nested_empty';
    return entry.user_id===u?'linked':'mismatch';
  }
  function condition(x){
    if(!Array.isArray(x))return ['unknown',null];
    if(!x.length)return ['none',null];
    if(x.length!==1||!obj(x[0]))return ['multiple_or_other',null];
    const f=x[0];
    if(!['paintwear','paint_wear','wear','float','磨损','磨损度'].includes(f.type))return ['other',null];
    // Preview only. Never remap a restricted buy order to the generic book.
    const vals=f.values;
    if(!Array.isArray(vals)||vals.length!==2||!vals.every(v=>
      (typeof v==='number'||typeof v==='string')&&/^(?:0(?:\.\d{1,9})?|1(?:\.0{1,9})?)$/.test(String(v))))
      return ['wear',null];
    return ['wear',Number(vals[0])<Number(vals[1])?vals.map(Number):null];
  }
  function orderKind(v){
    if(ident(v))return 'text';
    if(positive(v))return 'integer';
    if(typeof v==='string'&&/^#[0-9A-Za-z_-]{3,79}$/.test(v))return 'prefixed';
    return v===undefined?'missing':v===null?'null':'invalid';
  }
  async function parse(raw,goods,stamp,alias) {
    check(typeof raw==='string' && raw.length<=1800000,'body');
    let r;try{ r=JSON.parse(raw); }catch {err('body');}
    check(obj(r) && r.code==='OK','refused');
    const d=r.data;
    check(obj(d)&&d.page_num===1&&Array.isArray(d.items)&&d.items.length<=100,'schema');
    const evidence=[];
    const stats={rows:d.items.length,uid_missing:0,uid_null:0,uid_blank:0,uid_type:0,uid_invalid:0,
      uid_valid:0,profile_linked:0,conditioned:0,unknown_condition:0,invalid_quantity:0,
      expired_or_unknown:0,inactive_or_unknown:0,price_invalid:0,unrestricted:0,admissible:0};
    const lines=[],seen=new Set(),all=new Set(),generic=new Set();
    for(const x of d.items) {
      check(obj(x)&&x.goods_id===goods&&x.appid===730&&x.game==='csgo','wrong_product');
      const u=x.user_id;
      let category=!Object.hasOwn(x,'user_id')?'missing':u===null?'null':typeof u!=='string'?'type':
          !u.trim()?'blank':!ident(u)?'invalid':'valid';
      stats['uid_'+category]++;
      const named=category==='valid';
      if(named)all.add(u);
      const link=profile(d.user_infos,named,u),linked=link==='linked';
      if(linked)stats.profile_linked++;
      const cond=condition(x.specific);
      if(cond[0]==='unknown')stats.unknown_condition++;
      else if(cond[0]!=='none')stats.conditioned++;
      const num=intField(x.num,1000000), real=intField(x.real_num,1000000), frozen=intField(x.frozen_num,1000000);
      const quantity=positive(num[1])&&positive(real[1])&&real[1]<=num[1]&&frozen[1]===0;
      if(!quantity)stats.invalid_quantity++;
      const created=timeField(x.created_at,stamp[2],false),expiry=timeField(x.expire_time,stamp[1],true);
      const alive=created[2]==='past'&&expiry[2]==='future';
      if(!alive)stats.expired_or_unknown++;
      const active=['求购中','正在求购','进行中','有效'].includes(x.state_text) &&
         typeof x.state==='string' && x.state.length>0 && !/cancel|expir|invalid|fail|closed|stop|finish|inactive|frozen/i.test(x.state);
      if(!active)stats.inactive_or_unknown++;
      const p=fen(x.price); if(!p)stats.price_invalid++;
      const order_type=orderKind(x.id);
      const user=named?await alias('account',u):null;
      const oid=['text','integer','prefixed'].includes(order_type)?await alias('order',String(x.id)):null;
      evidence.push({user,oid,order_type,uid_shape:category,link,cond,fen:p,active,
        num,real,frozen,created,expiry,qty_ok:quantity,time_ok:alive});
      if(!named||cond[0]!=='none'||!p||!quantity)continue;
      stats.unrestricted++;generic.add(u);
      if(!linked||!alive||!active||!oid)continue;
      check(!seen.has(oid),'order_id');
      seen.add(oid);
      stats.admissible++;
      lines.push([user,oid,p,real[1]]);
    }
    stats.unique_raw=all.size;stats.unique_unrestricted=generic.size;
    const ads=evidence.filter(v=>v.user&&v.cond[0]==='none'&&v.fen&&v.active);
    const visible=new Set(ads.map(v=>v.user)).size;
    return {goods,stamp,stats,lines,diagnostic:{v:1,visible,rows:evidence}};
  }
  function ladder(lines) {
    const by=new Map();
    for(const [user,,p] of lines)by.set(user,Math.max(p,by.get(user)||0));
    return [...by.values()].sort((a,b)=>b-a);
  }
  function block(pages) {
    if(!pages.length)return null;
    const idx=sets.findIndex(z=>z.includes(pages[0].goods));
    check(idx>=0,'wrong_product');
    const first=new Map(),used=new Set();
    for(const p of pages) {
      check(sets[idx].includes(p.goods),'mixed_groups');
      if(first.has(p.goods))continue;
      for(const [,id] of p.lines){check(!used.has(id),'order_conflict');used.add(id);}
      first.set(p.goods,p);
    }
    const rows=[...first.values()],start=Math.min(...rows.map(p=>p.stamp[0]));
    const finish=Math.max(...rows.map(p=>p.stamp[1]));
    const server=rows.map(p=>p.stamp[2]);
    const depth=sets[idx].map(g=>first.has(g)?ladder(first.get(g).lines).length:null);
    return {group:groups[idx],depth,elapsed_ms:finish-start,
            four_with_five:depth.every(n=>n>=5)&&finish-start<=30000&&Math.max(...server)-Math.min(...server)<=30000,
            buyer_confirmation:false,execution_verified:false};
  }
  return {sets,groups,scope,clock,fen,parse,ladder,block};
})();
if(typeof module!=='undefined')module.exports=BuffAudit;
