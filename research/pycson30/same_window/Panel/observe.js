'use strict';
const Evidence=(()=>{
  // Restricted to the target product. Only price/count cells, explicit order and supplier-button attributes
  // and a timing verdict can be returned. No profile, link or name is read.
  function rendered(g, timing) {
    if(location.origin!=='https://buff.163.com'||location.pathname!=='/goods/'+g)return null;
    if(document.querySelector('[class*="captcha"]:not([hidden]),iframe[src*="captcha"]')) {
      for(const el of document.querySelectorAll('[class*="captcha"],iframe[src*="captcha"]'))
        if(el.offsetWidth&&el.offsetHeight)return {blocked:true};
    }
    for(const el of document.querySelectorAll('[role="dialog"],.popup,.modal,.dialog,.login-box')) {
      if(el.offsetWidth&&el.offsetHeight&&/登录|验证|访问受限|访问频繁|操作频繁|验证码/.test(el.innerText||''))return {blocked:true};
    }
    const text=c=>(c.innerText||'').replace(/\s+/g,'');
    let candidate=null;
    // Read only explicitly marked order keys. Never infer a buyer from an order key.
    function rowKey(row){
      const keys=new Set();
      for(const k of ['data-buy-order-id','data-buy-orderid','data-buyorderid','data-order-id','data-orderid']){
        if(row.hasAttribute(k))keys.add(row.getAttribute(k));
      }
      const match=/^buy_order_(.+)$/.exec(row.id||'');
      if(match)keys.add(match[1]);
      for(const node of row.querySelectorAll('[data-buy-order-id],[data-buy-orderid],[data-buyorderid]')){
        for(const k of ['data-buy-order-id','data-buy-orderid','data-buyorderid'])
          if(node.hasAttribute(k))keys.add(node.getAttribute(k))
      }
      if(!keys.size)return null;
      const key=keys.values().next().value;
      return keys.size===1&&/^(?:#[0-9A-Za-z_-]{3,79}|[0-9A-Za-z_-]{3,80})$/.test(key)?key:false;
    }
    // Public template hint. Read attributes on the action itself, never follow links.
    function action(row,header,fen,shown){
      const i=header.indexOf('操作');
      const nodes=Array.from(row.querySelectorAll('a.btn-supply-sell,a.cancel-buy-order'))
        .filter(a=>a.classList?.contains('btn-supply-sell')||a.classList?.contains('cancel-buy-order'));
      if(!nodes.length)return null;
      if(nodes.length!==1||i<0||header.lastIndexOf('操作')!==i||!row.cells[i]?.contains(nodes[0]))return false;
      const a=nodes[0],attr=k=>a.getAttribute('data-'+k);
      const own=a.classList.contains('cancel-buy-order');
      const oid=attr('orderid'), price=attr('price'), left=attr('remain-num');
      if(!a.offsetWidth||!a.offsetHeight||a.hasAttribute('disabled')||a.getAttribute('aria-disabled')==='true'||
         a.classList.contains('disabled')||own===a.classList.contains('btn-supply-sell')||
         !oid||!/^([0-9]{1,7})(?:\.\d{1,2}0*)?$/.test(price)||Math.round(Number(price)*100)!==fen||
         !/^(0|[1-9]\d{0,5})$/.test(left)||Number(left)!==shown)return false;
      if(own)return {oid,own:true};
      const buyer=attr('buyerid');
      if(attr('goodsid')!==String(g)||typeof buyer!=='string'||!/^[-_a-zA-Z0-9]{3,80}$/.test(buyer)||
         /^(?:0+|none|null|unknown|guest|anonymous|undefined|hidden|masked|private|false|true|default|[-_]+)$/i.test(buyer))return false;
      return {oid,buyer,own:false};
    }
    // Only return a classification. Never evaluate or export template text.
    function templateStatus(){
      const list=document.querySelectorAll('script#buying_list_pat[type="text/html"]');
      if(!list.length)return 'absent';
      if(list.length!==1)return 'ambiguous';
      const raw=list[0].textContent;
      if(typeof raw!=='string'||raw.length>160000)return 'unknown';
      const x=raw.replace(/<!--[\s\S]*?-->/g,'').replace(/\s+/g,'').replace(/'/g,'"');
      const expr='<%=item.num-item.frozen_num-item.real_num%>';
      const cells=x.split('<td').slice(1).map(y=>y.split('</td>')[0]);
      const visible=cells.filter(y=>y.includes('>'+expr)&&y.endsWith('>'+expr)).length;
      const tags=x.split('<a').slice(1).map(y=>y.split('</a>')[0]).filter(y=>y.includes('btn-supply-sell'));
      if(tags.length!==1||visible!==1)return 'unknown';
      const a=tags[0];
      const expected={'remain-num':expr,orderid:'<%=item.id%>',price:'<%=item.price%>',
           buyerid:'<%=user_infos[item.user_id].user_id%>'};
      return Object.entries(expected).every(([k,v])=>a.split('data-'+k+'=').length===2&&
             a.includes('data-'+k+'="'+v+'"'))?'matches_archive':'unknown';
    }
    // Only a labelled, visible order deadline. No buyer names, tooltips, payment
    // countdowns or unzoned dates. Never export the cell text.
    function deadline(row,col) {
      const c=row.cells[col];
      if(!c||!c.offsetHeight||!c.offsetWidth||c.colSpan!==1||c.rowSpan!==1||
         row.cells.length!==headerSize||Array.from(row.cells).some(k=>k.colSpan!==1||k.rowSpan!==1))return null;
      if(typeof c.checkVisibility==='function'&&!c.checkVisibility({visibilityProperty:true,opacityProperty:true}))return null;
      const z=/^(20\d\d-\d\d-\d\d)[ T](\d\d:\d\d:\d\d) *(Z|\+08:00|北京时间)$/.exec((c.innerText||'').trim());
      if(!z)return null;
      const iso=z[1]+'T'+z[2],t=Date.parse(iso+'Z');
      if(!Number.isSafeInteger(t)||new Date(t).toISOString()!==iso+'.000Z')return null;
      return t-(z[3]==='Z'?0:28800000);
    }
    let headerSize=0;
    for(const table of document.querySelectorAll('table')) {
      if(!table.offsetWidth||!table.offsetHeight)continue;
      const rows=Array.from(table.rows).filter(r=>r.offsetHeight>0);
      if(!rows.length||rows.length>101)continue;
      const header=Array.from(rows[0].cells,text);
      const q=header.indexOf('数量'),p=header.indexOf('求购单价');
      if(q<0||p<0||!header.includes('买家'))continue;
      if(candidate||[q,p].some(i=>header.lastIndexOf(header[i])!==i))return null;
      headerSize=header.length;
      const cols=header.map((h,i)=>/^(求购截止时间|求购到期时间|求购有效期至)$/.test(h)?i:-1).filter(i=>i>=0);
      const th=rows[0].cells[cols[0]];
      const tagged=timing&&cols.length===1&&th.offsetWidth&&th.offsetHeight&&
        (typeof th.checkVisibility!=='function'||th.checkVisibility({visibilityProperty:true,opacityProperty:true}))&&
        Array.from(rows[0].cells).every(c=>c.colSpan===1&&c.rowSpan===1);
      const values=[],orderKeys=[],actions=[],limits=[];
      for(const r of rows.slice(1)){
        if(!r.cells[q]||!r.cells[p])return null;
        const n=text(r.cells[q]),raw=text(r.cells[p]);
        if(raw.includes(',')&&!/^[¥￥]\d{1,3}(?:,\d{3}){1,2}(?:\.\d{1,2})?$/.test(raw))return null;
        const s=raw.replace(/,/g,'');
        const m=/^[¥￥](\d{1,7})(?:\.(\d{1,2}))?$/.exec(s);
        if(!/^\d{1,6}$/.test(n)||!m)return null;

        values.push([Number(m[1])*100+Number((m[2]||'').padEnd(2,'0')),Number(n)]);
        if(timing){
          const key=rowKey(r),a=action(r,header,...values.at(-1));
          if(tagged)limits.push(deadline(r,cols[0]));
          actions.push(a);
          orderKeys.push(a===false||(a&&key!==null&&key!==a.oid)?false:(a?a.oid:key));
        }
      }
      candidate={values};
      if(actions.some(a=>a!==null)){
        candidate.actions=actions;
        if(tagged)candidate.limits=limits;
        candidate.templateStatus=templateStatus();
      }
      if(timing){
        candidate.orderKeys=orderKeys;
        const [from,a,b]=timing;
        // Do not return URLs, query strings or arbitrary text to the panel.
        candidate.resource=false;
        try{
          const t=performance.timeOrigin;
          const events=performance.getEntriesByType('resource').filter(e=>{
            const u=new URL(e.name),p=u.searchParams;
            return u.origin===location.origin&&u.pathname==='/api/market/goods/buy_order'&&
              p.getAll('goods_id').length===1&&p.get('goods_id')===String(g)&&
              p.getAll('game').length===1&&p.get('game')==='csgo'&&
              (!p.has('page_num')||(p.getAll('page_num').length===1&&p.get('page_num')==='1'));
          });
          if(events.length===1){
            const e=events[0];
            candidate.resource=t>=from-2&&t<=a+2&&['fetch','xmlhttprequest'].includes(e.initiatorType)&&
                e.transferSize>0&&e.workerStart===0&&e.responseEnd>=e.startTime&&
                Math.abs(t+e.startTime-a)<=80&&Math.abs(t+e.responseEnd-b)<=80&&
                performance.now()>=e.responseEnd;
          }
        }catch{}
      }
    }
    return candidate;
  }
  const ok=x=>typeof x==='string'&&/^[0-9A-Za-z_-]{3,80}$/.test(x)&&
     !/^(?:0+|none|null|unknown|guest|anonymous|undefined|hidden|[-_]+)$/i.test(x);
  function value(x){
    if(ok(x))return x;
    if(Number.isSafeInteger(x)&&x>0&&ok(String(x)))return String(x);
    return null;
  }
  function profiles(){
    const fwd=new Map(),rev=new Map(),seen=new Map();
    let count=0,exact=0,typed=0,different=0,unknown=0;
    function add(raw){
      const d=JSON.parse(raw).data,map=d.user_infos;
      for(const row of d.items){
        count++;
        const key=row.user_id;
        if(!ok(key)||!map||!Object.hasOwn(map,key)){unknown++;continue}
        const nested=map[key]?.user_id, normalized=value(nested);
        if(!normalized){unknown++;continue}
        if(nested===key)exact++;else if(normalized===key)typed++;else different++;
        for(const [m,a,b] of [[fwd,key,normalized],[rev,normalized,key]]){
          if(!m.has(a))m.set(a,new Set());m.get(a).add(b);
        }
        if(!seen.has(key))seen.set(key,new Set());
        seen.get(key).add(row.goods_id);
      }
    }
    function summary(){
      const conflicts=m=>[...m.values()].filter(x=>x.size!==1).length;
      return {count,exact,typed,different,unknown,keys:fwd.size,nested:rev.size,
         split_keys:conflicts(fwd),shared_nested:conflicts(rev),
         consistent_across_titles:[...seen].filter(([u,gs])=>gs.size>1&&fwd.get(u).size===1&&
            rev.get(fwd.get(u).values().next().value).size===1).length};
    }
    return {add,summary};
  }
  // Match the full price multiset, then all quantities within each price.
  // Never assign a quantity to a specific user when a tied price is ambiguous.
  function quantities(rows,visible){
    const n=rows.length;
    if(!visible||!Array.isArray(visible.values)||visible.values.length!==n||n===0||
       visible.values.some(v=>!Array.isArray(v)||v.length!==2||
         !v.every(Number.isSafeInteger)||v[0]<=0||v[0]>999999999||v[1]<0||v[1]>1000000))return {status:'not_read'};
    const equal=(a,b)=>a.slice().sort((x,y)=>x-y).every((x,i)=>x===b[i]);
    const asks=new Map(),sums=new Map();
    for(const [p,q]of visible.values){if(!asks.has(p))asks.set(p,[]);asks.get(p).push(q)}
    for(const row of rows){if(!sums.has(row.fen))sums.set(row.fen,[]);sums.get(row.fen).push(row)}
    if(asks.size!==sums.size||[...sums].some(([p,g])=>asks.get(p)?.length!==g.length))return {status:'price_mismatch'};
    let ambiguous=0,unique=0;
    const fields={num:0,real:0,unfilled:0,unfrozen:0};
    for(const [p,rr]of sums){
      const qq=asks.get(p).sort((a,b)=>a-b);
      if(new Set(qq).size>1)ambiguous+=rr.length;else unique+=rr.length;
      const variants=rr.map(r=>{
        const a=r.num[1],b=r.real[1],c=r.frozen[1];
        return {num:a,real:b,unfilled:a===null||b===null||c===null?null:a-b-c,
          unfrozen:a===null||c===null?null:a-c};
      });
      for(const k of Object.keys(fields)){
        const arr=variants.map(v=>v[k]);
        if(arr.every(Number.isSafeInteger)&&equal(arr,qq))fields[k]+=rr.length;
      }
    }
    return {status:'price_multiset',num:fields.num,real:fields.real,unfilled:fields.unfilled,
            unfrozen:fields.unfrozen,ambiguous,unique,positive:visible.values.filter(v=>v[1]>0).length};
  }
  return {profiles,rendered,quantities};
})();
if(typeof module!=='undefined')module.exports=Evidence;

// Price-only fallback never distinguishes tied rows with unequal quantities.
const PairProof=(()=>{
  const ends=new WeakMap();
  function millis(x){
    if(typeof x==='string'&&/^[1-9][0-9]{9,12}$/.test(x))x=Number(x);
    if(!Number.isSafeInteger(x))return null;
    if(x>=1000000000&&x<10000000000)return x*1000;
    return x>=1000000000000&&x<10000000000000?x:null;
  }
  // Session-local, coarse time evidence. Keep updated_at OUT of the immutable
  // terms tag: otherwise a timestamp alone could look like a changed order.
  function updateField(row,d,born){
    if(!Object.hasOwn(row,'updated_at'))return ['missing',null];
    const raw=row.updated_at;
    if(raw===null)return ['null',null];
    if(typeof raw==='string'&&!raw.trim())return ['blank',null];
    if(raw===0||raw==='0')return ['zero',null];
    const t=millis(raw);
    if(t===null)return ['invalid',null];
    const unit=Number(raw)<10000000000?'s':'ms';
    if(born!==null&&t+(unit==='s'?999:0)<born)return ['before_creation',null];
    if(t>d+999)return ['after_date',null];
    if(t<d-240000)return ['older',null];
    return [unit,t-d];
  }
  // SKU page only. No profile, order id, payment credentials or unlisted
  // values enter a fingerprint. A clue is NOT a verified source or TTL.
  const listed=new Set(('allow_tradable_cooldown appid created_at expire_time fee frozen_amount '+
    'frozen_num game goods_id icon_url id num pay_expire_timeout pay_method pay_method_text price '+
    'real_num specific state state_text supported_pay_channels tradable_cooldown updated_at user_id').split(' '));
  const originKeys=['order_source','create_source','created_via','is_api','is_api_order','created_by_api'];
  const durationKeys=['never_expires','never_expire','no_expiry','is_permanent','expire_type','validity_type'];
  async function expiryProbe(r,alias){
    let extra=0,api=0,limit=0;
    const signs=[];
    for(const k of Object.keys(r)){
      if(listed.has(k))continue;
      const t=k.replace(/([a-z])([A-Z])/g,'$1_$2').toLowerCase();
      const src=originKeys.includes(k)||/(^|_)(api|origin|source|creator|client|created_by)(_|$)/.test(t);
      const ttl=durationKeys.includes(k)||/(^|_)(expiry|expires?|expiration|permanent|validity|valid_until|ttl|duration)(_|$)/.test(t);
      extra|=(src?1:0)|(ttl?2:0)|(!src&&!ttl?4:0);
    }
    // Closed syntax tests only. Unknown attributes and texts never leave the panel.
    for(const k of [...originKeys,...durationKeys]){
      if(!Object.hasOwn(r,k))continue;
      const src=originKeys.includes(k),flag=/^(is_|created_by_api|never_|no_expiry)/.test(k);
      const v=r[k], s=typeof v==='string'?v.trim().toLowerCase():'';
      const a=flag?(v===true?1:v===false?2:4):
        src?(['api','developer_api'].includes(s)?1:4):
        ['permanent','no_expiry','never'].includes(s)?1:['fixed','finite'].includes(s)?2:4;
      if(src)api|=a;else limit|=a;
      signs.push([k,a]);
    }
    const atom=x=>Number.isSafeInteger(x)||typeof x==='boolean'||x===null||
                      (typeof x==='string'&&x.length<=80);
    const basis=['state','state_text','pay_method','pay_method_text','pay_expire_timeout',
                 'supported_pay_channels','allow_tradable_cooldown','tradable_cooldown'];
    const values=basis.map(k=>Object.hasOwn(r,k)?[1,r[k]]:[0]);
    const known=values.every((v,i)=>v.length===1||atom(v[1])||
      (i===5&&Array.isArray(v[1])&&v[1].length<=16&&v[1].every(atom)));
    const tag=known?await alias('expiry-proxy',JSON.stringify(values)):null;
    const hint=signs.length?await alias('expiry-candidates',JSON.stringify(signs)):null;
    return [extra,api,limit,tag,hint];
  }
  async function bind(raw,alias,stamp,probe=false,priceTest=false){
    const d=JSON.parse(raw).data;
    const terms=['specific','pay_method','supported_pay_channels','allow_tradable_cooldown',
      'tradable_cooldown','fee','state','created_at','expire_time','pay_expire_timeout'];
    const out=[];
    for(const r of d.items){
      const map=d.user_infos,key=r.user_id;
      const usable=typeof key==='string'&&/^[0-9A-Za-z_-]{3,80}$/.test(key)&&
        !/^(?:0+|none|null|unknown|guest|anonymous|undefined|hidden|-+|_+)$/i.test(key);
      const nested=usable&&map&&typeof map==='object'&&!Array.isArray(map)&&
         Object.hasOwn(map,key)?map[key]?.user_id:null;
      const id=typeof nested==='string'?nested:Number.isSafeInteger(nested)&&nested>0?String(nested):'';
      const ok=/^[0-9A-Za-z_-]{3,80}$/.test(id)&&!/^(?:0+|none|null|unknown|guest|anonymous|undefined|hidden|[-_]+)$/i.test(id);
      const profile=ok?await alias('account',id):null;
      const basket=terms.map(k=>Object.hasOwn(r,k)?[1,r[k]]:[0]);
      const tag=await alias('terms',JSON.stringify(basket));
      const fee=typeof r.fee==='string'&&/^\d{1,7}(?:\.\d{1,2}0*)?$/.test(r.fee)?
        (Number(r.fee)===0?'zero':BuffAudit.fen(r.fee)===Math.ceil(BuffAudit.fen(r.price)*15/1000)?'nominal':'other'):'unknown';
      const pay=Array.isArray(r.supported_pay_channels)&&r.supported_pay_channels.length>0&&
        r.supported_pay_channels.every(x=>typeof x==='string'&&x.trim())&&Number.isSafeInteger(r.pay_method);
      const cool=Object.hasOwn(r,'tradable_cooldown')&&[0,1].includes(r.allow_tradable_cooldown);
      // Negative evidence only, from this response. Never look up a shop.
      const info=profile?map[key]:null;
      const rawShop=info&&Object.hasOwn(info,'shop_id')?info.shop_id:null;
      const sid=typeof rawShop==='string'?rawShop:
         Number.isSafeInteger(rawShop)&&rawShop>0?String(rawShop):'';
      const valid=/^[A-Za-z0-9_-]{3,80}$/.test(sid)&&
          !/^(?:0+|unknown|undefined|hidden|anonymous|none|null|false|true|guest|default|private|masked|[-_]+)$/i.test(sid);
      const shop=valid?await alias('shop',sid):null;
      const meta={profile,tag,fee,pay,cool,shown:null,...(shop?{shop}:{})};
      if(stamp){
        // Send only bounded differences to the local process. No absolute
        // timestamps or credentials. No expiry inferred from payment timeout.
        const start=millis(r.created_at),end=millis(r.expire_time);
        ends.set(meta,end);
        if(probe)meta.ep=await expiryProbe(r,alias);
        // Separate session-only equality test. The original full tag stays intact.
        if(probe&&priceTest&&r.expire_time===null&&fee==='nominal'){
          const fixed=basket.filter((v,i)=>terms[i]!=='fee');
          meta.rp=await alias('fixed-bid-terms',JSON.stringify(fixed));
        }
        meta.ut=updateField(r,stamp[2],start);
        meta.tm=[start===null?null:Math.max(-45001,Math.min(1001,start-stamp[2])),
                 end===null?null:Math.max(0,Math.min(60001,end-stamp[1]))];
      }
      out.push(meta);
    }
    return out;
  }
  function display(page,dom){
    const table=new Map();
    for(const [p,n]of dom.values){
      if(!table.has(p))table.set(p,n);
      else if(table.get(p)!==n)table.set(p,null);
    }
    page.diagnostic.rows.forEach((r,i)=>{page.paired[i].shown=table.get(r.fen)??null});
  }
  // Order numbers are reduced to the same per-session aliases as the response
  // before they can leave the extension. No ID or ordinal fallback on conflicts.
  async function reconcile(page,dom,alias){
    const rows=page.diagnostic.rows,plain=Evidence.quantities(rows,dom);
    if(plain.status!=='price_multiset')return plain;
    if(!dom.actions&&(dom.orderKeys===undefined || (Array.isArray(dom.orderKeys)&&dom.orderKeys.length===rows.length&&
        dom.orderKeys.every(k=>k===null)))){
      display(page,dom);
      page.screen={kind:'price_only'};
      return plain;
    }
    const reject=kind=>{
      for(const m of page.paired)m.shown=null;
      page.screen={kind};
      return {status:'not_read'}
    };
    if(dom.resource!==true)return reject('time_unbound');
    if(!Array.isArray(dom.orderKeys)||dom.orderKeys.length!==rows.length||dom.orderKeys.some(k=>typeof k!=='string'||!/^(?:#[0-9A-Za-z_-]{3,79}|[0-9A-Za-z_-]{3,80})$/.test(k)))return reject('partial_keys');
    const keys=await Promise.all(dom.orderKeys.map(k=>alias('order',k)));
    const byKey=new Map(keys.map((k,i)=>[k,dom.values[i]]));
    if(byKey.size!==rows.length||new Set(rows.map(r=>r.oid)).size!==rows.length||
       rows.some(r=>!r.oid||byKey.get(r.oid)?.[0]!==r.fen))return reject('conflict');
    page.screen={kind:'keyed',cells:keys.map((k,i)=>[k,...dom.values[i]])};
    if(dom.actions){
      if(!Array.isArray(dom.actions)||dom.actions.length!==rows.length||
         dom.actions.some((a,i)=>!a||a.oid!==dom.orderKeys[i]||typeof a.own!=='boolean'||
          (!a.own&&typeof a.buyer!=='string')))return reject('partial_keys');
      const attrs=await Promise.all(dom.actions.map(async(a,i)=>[keys[i],a.own?null:await alias('account',a.buyer)]));
      const lookup=new Map(attrs);
      for(const [i,r] of rows.entries()){
        const buyer=lookup.get(r.oid);
        if(buyer!==null&&(!r.user||buyer!==page.paired[i].profile))return reject('buyer_conflict');
        const [n,b,f]=[r.num[1],r.real[1],r.frozen[1]];
        if(![n,b,f].every(Number.isSafeInteger)||n<=0||Math.min(b,f)<0||
           n-b-f!==byKey.get(r.oid)[1])return reject('remain_conflict');
      }
      if(Array.isArray(dom.limits)&&dom.limits.length===keys.length){
        const times=new Map(keys.map((k,i)=>[k,dom.limits[i]]));
        for(const [i,r] of rows.entries()){
          const e=times.get(r.oid),m=page.paired[i];
          if(!m.tm||!lookup.get(r.oid))continue;
          m.dd=null;
          if(!Number.isSafeInteger(e)||e%1000!==0||e<1e12||e>=1e13)continue;
          const exact=ends.get(m);
          if(exact!==null&&exact!==undefined&&e!==exact){m.dd='conflict';continue}
          m.dd=[Math.min(66001,Math.max(0,e-page.stamp[1])),await alias('deadline',String(e))];
        }
      }
      page.screen.actions=attrs;
      page.screen.template=dom.templateStatus??'absent';
    }
    rows.forEach((r,i)=>{page.paired[i].shown=byKey.get(r.oid)[1]});
    return plain;
  }
  return {bind,display,reconcile};
})();
if(typeof module!=='undefined')module.exports.pair=PairProof;
