'use strict';
// One target and two observations. Only aggregate statistics may leave this closure.
const PC = (() => {
  const template = ['109917','109937','50146','2137'];
  const url = 'https://api.youpin898.com/api/youpin/bff/trade/purchase/order/getTemplatePurchaseOrderListPC';
  const order = ['purchaseNo','orderNo','purchaseOrderNo','purchaseOrderId','orderId','id'];
  const buyers = ['userId','buyerId','buyerUserId','purchaseUserId','user_id','buyer_id','buyer.userId','userInfo.userId'];
  const remaining = ['surplusQuantity','remainingQuantity','remainingCount','remainNum','remainingNum','surplusNum','residueNum'];
  const known = [...order,...buyers,...remaining,'templateId','commodityTemplateId','purchaseNum','supplyQuantity',
    'purchasePrice','unitPrice','minAbrade','maxAbrade','typeId','status','autoAccept','autoReceived','abradeText','fadeText','conditions','quantity'];
  const priv = new WeakMap(), display = new WeakMap();
  const obj = x => x !== null && typeof x === 'object' && !Array.isArray(x);
  const has = (x,k) => obj(x) && Object.hasOwn(x,k);
  const field = (r,p) => p.split('.').reduce((x,k)=>has(x,k)?x[k]:undefined,r);
  const id = x => (typeof x==='string' && /^[1-9]\d{0,24}$/.test(x)) ||
    (Number.isSafeInteger(x) && x>0) ? String(x) : null;
  const check = b => {if(!b) throw Error('shape')};
  const one = (r,keys) => {
    const present=keys.filter(k=>has(r,k));
    return present.length===1?r[present[0]]:undefined;
  };
  const route = r => r?.request?.method==='POST' && r.request.url===url;
  function bind(r){
    check(route(r));
    const s=r.request.postData?.text;
    check(typeof s==='string' && s.length<8192);
    const b=UU.parse(s), product=template.indexOf(id(b.templateId));
    check(product>=0 && id(b.pageIndex)==='1' && id(b.pageSize) && +b.pageSize<=200);
    // No request data retained except product index, page size and filter state.
    const custom=Object.keys(b).some(k=>!['templateId','pageIndex','pageSize','minAbrade','maxAbrade','typeId'].includes(k))
      || [['minAbrade',0],['maxAbrade',1],['typeId',-1]].some(([k,v])=>has(b,k)&&String(b[k])!==String(v));
    return {product,size:+b.pageSize,custom};
  }
  function shape(v){
    if(v===undefined)return 'missing';
    if(v===null)return 'null';
    if(typeof v==='string'&&!v.trim())return 'blank';
    return id(v)?'numeric_code':'other';
  }
  function count(n){
    return /^(0|[1-9]\d{0,2})$/.test(typeof n==='string'||Number.isSafeInteger(n)?String(n):'!')?Number(n):null;
  }
  function qty(r){
    const total=count(r.purchaseNum),done=count(r.supplyQuantity);
    const present=remaining.filter(k=>has(r,k));
    if(present.length>1)return 'ambiguous';
    if(has(r,'purchaseNum')&&total===null||has(r,'supplyQuantity')&&done===null||
       done!==null&&total!==null&&done>total)return 'invalid';
    if(!present.length)return done!==null&&total!==null?'difference_only':total!==null?'total_only':'missing';
    const n=count(r[present[0]]);
    if(n===null||total!==null&&(n>total||done!==null&&n+done!==total))return 'invalid';
    return n?'positive_field':'zero';
  }
  function wear(r){
    if(!has(r,'minAbrade')&&!has(r,'maxAbrade'))return 'missing';
    const xs=[r.minAbrade,r.maxAbrade];
    if(!xs.every(x=>['string','number'].includes(typeof x)&&/^(0(\.\d{1,9})?|1(\.0{1,9})?)$/.test(String(x))))return 'unresolved';
    return +xs[0]<+xs[1]?'range_fields':'invalid';
  }
  function price(r){
    const x=one(r,['purchasePrice','unitPrice']);
    return ['string','number'].includes(typeof x)&&/^(0|[1-9]\d{0,7})(\.\d{1,2})?$/.test(String(x))&&+x>0;
  }
  // Only the purchaseNo/userId path is supported by the specific PC reader.
  // Text may indicate a restriction. Never substitute it for numeric endpoints.
  // Ephemeral equality check, never a user key. Refuse masking or truncation.
  function label(s){
    if(typeof s!=='string'||s.length>128||!s.trim()||
       /[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069*＊…]|\.\.\./u.test(s))return null;
    return s.trim();
  }
  // Consistency across reads does not establish that the terms are understood.
  // Only the native purchaseNo/userId projection is used to price a candidate.
  const supported=new Set(['purchaseNo','userId','purchasePrice','surplusQuantity','purchaseNum',
    'supplyQuantity','minAbrade','maxAbrade','userName','templateId','commodityTemplateId',
    'marketHashName','market_hash_name','commodityName','autoReceived','autoAccept',
    'abradeText','fadeText','conditions','buyer','userInfo',...buyers.filter(k=>!k.includes('.'))]);
  const titles=['格洛克 18 型','M4A1消音版','AWP','法玛斯'].map((n,i)=>
    n+'（StatTrak™） | '+['大金牙','蒸汽波','野火','纪念碑'][i]+' (久经沙场)');
  function blocker(r,product){
    const u=id(r.userId);
    for(const k of buyers){
      const v=field(r,k);
      if(v!==undefined&&id(v)!==u)return 'account';
    }
    for(const k of ['buyer','userInfo'])if(has(r,k)){
      if(!obj(r[k])||id(r[k].userId)!==u)return 'account';
      if(Object.keys(r[k]).some(name=>name!=='userId'))return 'other';
    }
    if(has(r,'commodityName')&&![titles[product],UU.names[product]].includes(r.commodityName))return 'product';
    if(has(r,'quantity'))return 'quantity';
    for(const k of ['abradeText','fadeText','conditions'])
      if(has(r,k)&&r[k]!==null&&r[k]!=='')return 'terms';
    for(const k of ['autoReceived','autoAccept'])
      if(has(r,k)&&![true,false,0,1].includes(r[k]))return 'other';
    if(has(r,'autoReceived')&&has(r,'autoAccept')&&!!r.autoReceived!==!!r.autoAccept)return 'other';
    if(Object.keys(r).some(k=>!supported.has(k)))return 'other';
    return null;
  }
  function nativeFields(r,product,withLabels=false){
    if(!price(r)||!has(r,'purchasePrice')||!has(r,'surplusQuantity')||qty(r)!=='positive_field')return null;
    const surplus=count(r.surplusQuantity),total=count(r.purchaseNum),done=count(r.supplyQuantity);
    const partial=total!==null&&done!==null&&done>0&&total===surplus+done;
    const band=wear(r);
    const text=typeof r.abradeText==='string'&&r.abradeText.trim().length>0;
    // Retain no new columns in the export. Do not silently ignore an unknown term change.
    const fixed=Object.keys(r).filter(k=>!['surplusQuantity','supplyQuantity','userName'].includes(k)).sort();
    const limits=band==='range_fields'?[UU.fixed(r.minAbrade,9),UU.fixed(r.maxAbrade,9)]:null;
    // A second, diagnostic-only path requires three reconciled counters.
    const counters=total!==null&&done!==null&&!has(r,'quantity')?{total,done}:null;
    return {block:blocker(r,product),label:withLabels?label(r.userName):null,surplus,counters,partial,band,text,limits,fen:UU.fixed(r.purchasePrice,2),signature:JSON.stringify(fixed.map(k=>[k,r[k]]))};
  }
  const inc=(d,k)=>d[k]=(d[k]||0)+1;
  function read(body,request,clock,withLabels=false){
    check(obj(body)&&body.success!==false&&!body.error);
    for(const k of ['code','Code'])if(has(body,k))check([0,200,'0','200'].includes(body[k]));
    const box=one(body,['data','Data']);
    const list=one(box,['purchaseOrderResponseList','response']);
    check(Array.isArray(list)&&list.length>0&&list.length<=request.size&&list.every(obj));
    const product=request.product, target=template[product];
    check(target && [box,...list].every(r=>
      ['templateId','commodityTemplateId'].every(k=>!has(r,k)||id(r[k])===target)&&
      ['marketHashName','market_hash_name'].every(k=>!has(r,k)||r[k]===UU.names[product])));
    const report={product,clock,filtered_or_extra:request.custom,rows:list.length,
      priced:0,row_template:0,unknown_fields_on_rows:0,quantity:{},wear:{},present:{},shapes:{},distinct:{},links:[]};
    if(has(box,'purchaseOrderResponseList')){
      report.pc_source={positive_rows:0,reconciled_rows:0,partial_rows:0,text_only_rows:0};
      for(const r of list){
        const f=nativeFields(r,product);
        if(!f)continue;
        report.pc_source.positive_rows++;
        if(f.counters)report.pc_source.reconciled_rows++;
        if(f.partial)report.pc_source.partial_rows++;
        if(f.band==='missing'&&f.text)report.pc_source.text_only_rows++;
      }
    }
    const freq={},allOrders=new Set(),maps=new Map();
    for(const k of order){
      const f=freq[k]=new Map();
      for(const r of list){
        const v=id(r[k]);
        if(v){f.set(v,(f.get(v)||0)+1);allOrders.add(v)}
      }
    }
    for(const r of list){
      if(price(r))report.priced++;
      if(has(r,'templateId')||has(r,'commodityTemplateId'))report.row_template++;
      if(Object.keys(r).some(k=>!known.includes(k)))report.unknown_fields_on_rows++;
      inc(report.quantity,qty(r));inc(report.wear,wear(r));
      for(const k of known)if(field(r,k)!==undefined)inc(report.present,k);
    }
    for(const k of [...order,...buyers]){
      const types=report.shapes[k]={},seen=new Set();
      for(const r of list){
        const v=field(r,k),code=id(v);
        if(buyers.includes(k)&&allOrders.has(code)){inc(types,'order_echo');continue}
        inc(types,shape(v));
        if(code)seen.add(code);
      }
      report.distinct[k]=seen.size;
    }
    for(const o of order)for(const b of buyers){
      const map=new Map(),users=new Set(),complete=new Set();
      for(const [index,r] of list.entries()){
        const n=id(r[o]),u=id(field(r,b));
        if(!n||!u||allOrders.has(u)||freq[o].get(n)!==1)continue;
        const full=price(r)&&qty(r)==='positive_field'&&wear(r)==='range_fields'&&!request.custom;
        // Compare selected fields exactly. Never interpret field presence as eligibility.
        const terms=JSON.stringify(known.map(k=>[field(r,k)!==undefined,field(r,k)]));
        const native=report.pc_source&&o==='purchaseNo'&&b==='userId'?nativeFields(r,product,withLabels):null;
        map.set(n,{u,terms,full,index,native});
        users.add(u);if(full)complete.add(u);
      }
      if(map.size){
        maps.set(o+'/'+b,map);
        report.links.push({order:o,buyer:b,linked_rows:map.size,distinct:users.size,with_fields:complete.size});
      }
    }
    {
      const raw=list.map(r=>{
        const total=count(r.purchaseNum),filled=count(r.supplyQuantity);
        const amount=one(r,['purchasePrice','unitPrice']);
        return {label:withLabels?label(r.userName):null,fen:price(r)?Math.round(Number(amount)*100):null,
          purchaseNum:total,quantity:count(r.quantity),
          surplusQuantity:nativeFields(r,product)?.surplus??null,
          difference:total!==null&&filled!==null&&total>=filled?total-filled:null,
          explicit:qty(r)==='positive_field'?count(one(r,remaining)):null};
      });
      display.set(report,{raw});
    }
    priv.set(report,maps);
    return report;
  }
  function tiedRows(raw,v){
    if(!Array.isArray(v.labels)||v.labels.length!==raw.length)return [];
    const shown=new Map(),source=new Map();
    function add(map,key,value){
      if(!map.has(key))map.set(key,[]);
      map.get(key).push(value);
    }
    v.pairs.forEach(([p,n],i)=>add(shown,p+'/'+n,label(v.labels[i])));
    raw.forEach((r,i)=>add(source,r.fen+'/'+r.surplusQuantity,i));
    const sizes=raw.map(()=>0);
    for(const [key,indices] of source){
      const names=shown.get(key),n=indices.length;
      if(n<2||names?.length!==n||new Set(names).size!==n||names.includes(null))continue;
      const remaining=new Set(names);
      if(indices.every(i=>remaining.delete(raw[i].label)))for(const i of indices)sizes[i]=n;
    }
    return sizes;
  }
  function align(page,v,at,after){
    const tmp=display.get(page);
    if(!tmp?.raw)return;
    const m=Display.match(tmp.raw,v,page.clock,at,after);
    if(m.fits?.surplusQuantity)m.tie=tiedRows(tmp.raw,v);
    display.set(page,m);
    page.table={status:m.status};
    if(m.tie&&Array.isArray(v.labels))page.table.tie_matched_rows=m.tie.filter(Boolean).length;
    if(m.fits)Object.assign(page.table,{at:m.at,document_start:m.origin,
      unique_rows:m.unique,partial_rows:m.partial,models:Object.keys(m.fits)});
  }
  // Diagnose ownership BEFORE testing wear. Unknown accounts never enter.
  // Count every row at the cutoff, including equal prices with different quantities.
  function accountPressure(rows,firstCount,secondCount){
    const desc=(a,b)=>b-a;
    const prices=rows.map(r=>r.fen).sort(desc),best=new Map();
    for(const {code,fen} of rows)best.set(code,Math.max(fen,best.get(code)??0));
    const levels=[...best.values()].sort(desc);
    const seats=[3,4,5].map(rank=>{
      if(prices.length<rank)return null;
      const cutoff=prices[rank-1],prefix=rows.filter(e=>e.fen>=cutoff);
      const accounts=new Set(prefix.map(e=>e.code));
      const groups=new Map();
      for(const {code,key} of prefix){
        if(!groups.has(key))groups.set(key,[]);
        groups.get(key).push(code);
      }
      const tied=new Set(),seen=new Set(),shared=new Set();
      for(const ids of groups.values()){
        for(const id of new Set(ids)){
          if(ids.length>1)tied.add(id);
          if(seen.has(id))shared.add(id);
          seen.add(id);
        }
      }
      return {rows:prefix.length,accounts:accounts.size,
        tied_shared_accounts:[...tied].filter(id=>shared.has(id)).length,
        shortfall:Math.max(0,rank-accounts.size),
        drop_fen:levels.length<rank?null:cutoff-levels[rank-1]};
    });
    return {scope:'repeat_order_codes_before_wear_not_eligible',rows:rows.length,
      unmatched:[firstCount-rows.length,secondCount-rows.length],accounts:best.size,
      residual234:seats};
  }
  function nativePair(a,b,left,right,models,targets){
    const path='purchaseNo/userId',first=priv.get(a).get(path),next=priv.get(b).get(path);
    const screen=models.includes('surplusQuantity');
    // A missing total or supply count cannot falsify the total model.
    const contradicts=(page,view)=>page.pc_source.partial_rows>0&&view.totalAvailable&&
      !Object.hasOwn(view.fits,'purchaseNum');
    const rejectsTotal=screen&&(contradicts(a,left)||contradicts(b,right));
    const stable=new Set(),visible=new Set(),numeric=new Set(),textOnly=new Set(),partial=new Set();
    const unique=[],grouped=[],decreases=[],ties=new Map(),repeated=[];
    const blocked={},before=new Set(),after=new Set();
    let lower=0,higher=0,changed=0;
    for(const [n,p] of first||[]){
      const q=next?.get(n),x=p.native,y=q?.native;
      if(!x||!y||p.u!==q.u)continue;
      if(x.signature!==y.signature){changed++;continue}
      // A smaller count may also be an edit, never evidence of a fill.
      if(x.surplus!==y.surplus){
        if(x.surplus>y.surplus)lower++;else higher++;
        // Both observations must independently explain the rendered table.
        // Never treat a smaller balance as trade evidence or as a stable row.
        if(targets&&screen&&!x.block&&!y.block&&x.limits&&x.counters&&y.counters&&
           x.counters.total===y.counters.total&&x.surplus>y.surplus&&
           x.surplus-y.surplus===y.counters.done-x.counters.done&&
           left.fits.surplusQuantity[p.index]&&right.fits.surplusQuantity[q.index]){
          const span=UU.band(a.product,...x.limits);
          if(span)decreases.push({span,code:p.u,fen:x.fen});
        }
        continue;
      }
      if(p.terms!==q.terms){changed++;continue}
      const reason=x.block||y.block;
      if(screen&&x.limits){
        before.add(p.u);
        if(reason)inc(blocked,reason);
        else after.add(p.u);
      }
      if(reason==='account')continue;
      stable.add(p.u);
      if(targets&&screen)repeated.push({code:p.u,fen:x.fen,key:x.fen+'/'+x.surplus});
      // A tie is not evidence of a specific display row. Keep the two bounds separate.
      const span=screen&&!reason&&x.limits?UU.band(a.product,...x.limits):null;
      if(span)grouped.push({span,code:p.u,fen:x.fen});
      if(targets&&span&&x.label&&x.label===y.label&&left.tie[p.index]>1&&
         left.tie[p.index]===right.tie[q.index]){
        const key=x.fen+'/'+x.surplus;
        if(!ties.has(key))ties.set(key,{size:left.tie[p.index],entries:[]});
        ties.get(key).entries.push({span,code:p.u,fen:x.fen});
      }
      if(!screen||!left.fits.surplusQuantity[p.index]||!right.fits.surplusQuantity[q.index])continue;
      if(span)unique.push({span,code:p.u,fen:x.fen});
      visible.add(p.u);
      if(x.partial&&y.partial)partial.add(p.u);
      if(x.band==='range_fields')numeric.add(p.u);
      if(x.band==='missing'&&x.text)textOnly.add(p.u);
    }
    // A sweep may join adjacent intervals with different fifth users.
    // Require one unchanged order per user to cover the whole uncertainty band.
    // An account's high bid outside this ten's wear band cannot price its lower, valid bid.
    // A partial match is not enough, even if the rest of the page agrees.
    const closed=[...ties.values()].filter(({size,entries})=>
      size===entries.length&&new Set(entries.map(e=>e.code)).size===size);
    const whole={unique:[],grouped:[],group_ranks:[],ranks:[],with_ties:[],tie_ranks:[],with_decrease:[],sensitivity:[]};
    const ladder=best=>best.size<5?null:[...best.values()].sort((a,b)=>b-a).slice(2,5);
    if(targets&&screen)for(const [low,high] of targets){
      const covers=({span:[l,h]})=>UU.cmp(l,low)<=0&&UU.cmp(high,h)<0;
      const best=new Map();
      for(const entry of unique)if(covers(entry))
        best.set(entry.code,Math.max(best.get(entry.code)??0,entry.fen));
      whole.unique.push(best.size);
      // Relax only display-row assignment. Keep order, account and full-band checks.
      const pooled=new Map();
      for(const e of grouped)if(covers(e))
        pooled.set(e.code,Math.max(pooled.get(e.code)??0,e.fen));
      whole.grouped.push(pooled.size);
      whole.group_ranks.push(ladder(pooled));
      // Drop strongest buyer, then take residual ranks two through four.
      whole.ranks.push(ladder(best));
      const joined=new Map(best);
      for(const {entries} of closed)if(entries.every(covers)){
        for(const e of entries)joined.set(e.code,Math.max(joined.get(e.code)??0,e.fen));
      }
      whole.with_ties.push(joined.size);
      whole.tie_ranks.push(ladder(joined));
      // Add to the SAME map, so a second order cannot add a second buyer.
      for(const entry of decreases)if(covers(entry))
        best.set(entry.code,Math.max(best.get(entry.code)??0,entry.fen));
      whole.with_decrease.push(best.size);
      whole.sensitivity.push(ladder(best));
    }
    return {...(targets&&screen?{whole_band:whole,
      account_pressure:accountPressure(repeated,a.rows,b.rows),
      closed_tie_rows:closed.reduce((n,t)=>n+t.size,0),
      reconciled_decrease_rows:decreases.length}:{}),
      five_ranges:screen?{unique:UU.sweep(unique),grouped:UU.sweep(grouped)}:null,
      numeric_screen:screen?{before_accounts:before.size,after_accounts:after.size,
        blocked_rows:blocked}:null,
      path,stable_positive_codes:stable.size,lower_rows:lower,higher_rows:higher,
      changed_other_rows:changed,display_matched:screen,display_rejects_purchaseNum:rejectsTotal,
      partial_display_codes:screen?partial.size:null,
      unique_display_codes:screen?visible.size:null,numeric_range_codes:screen?numeric.size:null,
      text_without_range_codes:screen?textOnly.size:null};
  }
  function compare(a,b,targets=null){
    const x=a.clock,y=b.clock;
    const result={status:'time_unproven',links:[],verified_buyers:0,eligible_windows:0,locked:false,ev:null};
    if(!x||!y||x.end>=y.start||y.end-x.start>30000||y.date<=x.date||
      Math.max(-5000,x.date-x.end,y.date-y.end)>Math.min(5000,x.date+999-x.start,y.date+999-y.start))return result;
    check(a.product===b.product&&priv.has(a)&&priv.has(b));
    result.status='timed_fields_only';
    const left=display.get(a),right=display.get(b);
    const bound=left?.fits&&right?.fits&&left.at<right.origin&&right.at-x.start<=30000&&
      !a.filtered_or_extra&&!b.filtered_or_extra;
    const models=bound?Object.keys(left.fits).filter(k=>right.fits[k]):[];
    if(a.table||b.table)result.table_models=models;
    if(a.pc_source&&b.pc_source&&!a.filtered_or_extra&&!b.filtered_or_extra)
      result.pc_surplus=nativePair(a,b,left,right,models,targets);
    for(const [path,first] of priv.get(a)){
      const next=priv.get(b).get(path),same=new Set(),full=new Set();
      const joined=new Map(models.map(k=>[k,new Set()]));
      let rebound=0,matched=0,changed=0;
      for(const [n,p] of first){
        const q=next?.get(n);
        if(!q)continue;
        matched++;
        if(p.u!==q.u){rebound++;continue}
        same.add(p.u);
        if(p.terms!==q.terms){changed++;continue}
        if(p.full&&q.full){
          full.add(p.u);
          for(const [k,seen] of joined)if(left.fits[k][p.index]&&right.fits[k][q.index])seen.add(p.u);
        }
      }
      result.links.push({path,matched,rebound,changed,repeat_codes:same.size,repeat_with_fields:full.size,
        ...(models.length?{unique_display_by_model:Object.fromEntries([...joined].map(([k,v])=>[k,v.size]))}:{})});
    }
    return result;
  }
  return {route,bind,read,align,compare,forget:p=>{priv.delete(p);display.delete(p)}};
})();
