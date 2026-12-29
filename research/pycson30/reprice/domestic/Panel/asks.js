'use strict';
// Passive observation only. Layout reference (third party, not a venue guarantee):
// https://buff163api.com/api-reference/internal-api-prices/list-internal-sell-orders/
// Product candidates from ModestSerhat/cs2-marketplace-ids, blob
// 304946c08251ed2dd7083b2f8568893c594c6441. Check the response name independently.
const AskSource = (() => {
  const products = new Map([
    [968295, [0,'StatTrak™ UMP-45 | Neo-Noir (Field-Tested)',15,38]],
    [968412, [0,'StatTrak™ UMP-45 | Neo-Noir (Well-Worn)',38,45]],
    [968366, [0,'StatTrak™ UMP-45 | Neo-Noir (Battle-Scarred)',45,100]],
    [773704, [1,'StatTrak™ AUG | Death by Puppy (Field-Tested)',15,38]]
  ]);
  const obj = x => x!==null && typeof x==='object' && !Array.isArray(x);
  const same = (x,n) => x===n || x===String(n);
  const yes = x => x===true || x===1 || x==='1' || x==='true';
  const no = x => x===false || x===0 || x==='0' || x==='false';
  const supplied = x => x!==undefined && x!==null && x!=='';
  function identity(x,asset) {
    if(Number.isSafeInteger(x)&&x>0)x=String(x);
    if(typeof x!=='string')return;
    if(asset)return /^[1-9]\d{0,19}$/.test(x)&&BigInt(x)<=18446744073709551615n?x:undefined;
    if(/^#?[\w-]{3,80}$/.test(x)&&!/^#?(?:0+|unknown|undefined|null|none|hidden|[-_]+)$/i.test(x))return x;
  }
  function inBand(wear,lo,hi) {
    if(typeof wear!=='string'||! /^(?:0\.\d{1,30}|1(?:\.0{1,30})?)$/.test(wear))return false;
    // Preserve the decimal as given, including near a wear boundary.
    const d=10n**BigInt((wear.split('.')[1]||'').length);
    const n=100n*BigInt(wear.replace('.',''));
    return n>=BigInt(lo)*d && (hi===100||n<BigInt(hi)*d);
  }
  function state(x) {
    const live=v=>typeof v==='string'&&/^(?:在售|在售中|出售中|售卖中|正在出售|selling|on[_ ]?sale|listed|for sale)$/i.test(v.trim());
    const numeric=v=>Number.isSafeInteger(v)&&v>=0||typeof v==='string'&&/^\d{1,3}$/.test(v);
    const a=x.state,b=x.state_text;
    if(supplied(b)&&!live(b))return 'inactive';
    if(supplied(a)&&!numeric(a)&&!live(a))return 'state_conflict';
    if([x.is_sold,x.is_locked,x.is_frozen,x.is_reserved,x.cancelled,x.is_presale].some(yes)||
      [x.available,x.is_on_sale,x.can_buy,x.tradable,x.asset_info.tradable].some(no))
      return 'state_conflict';
    // Numeric state codes have no documented mapping. Do not promote one
    // to an active listing without an explicit positive state label.
    if(!live(a)&&!live(b))return 'unknown_state';
    return null;
  }
  async function parse(raw,goods,stamp,alias) {
    if(!products.has(goods))throw Error('wrong_product');
    if(!Array.isArray(stamp)||stamp.length!==3||!stamp.every(Number.isSafeInteger)||
       stamp[0]<=0||stamp[0]>stamp[1]||stamp[2]<=0)throw Error('clock');
    if(typeof raw!=='string'||raw.length>1800000)throw Error('body');
    let parsed;
    try {parsed=JSON.parse(raw);} catch {throw Error('body');}
    if(!obj(parsed)||parsed.code!=='OK')throw Error('refused');
    const [family,name,lo,hi]=products.get(goods);
    const d=parsed.data;
    const rows=[];
    const counts={rows:0,conditional:0,verified:0,unsupported:0,wrong_product:0,
      missing_name:0,missing_asset:0,missing_order:0,bad_price:0,bad_wear:0,
      inactive:0,unknown_state:0,state_conflict:0,opaque_state:0,cooldown:0,
      cooldown_unknown:0,own:0,owner_unknown:0,payment_blocked:0,payment_unknown:0,
      repeated_asset:0,repeated_order:0,duplicate_or_conflict:0};
    const page={goods,stamp:stamp.slice(),rows,counts};
    if(!obj(d)||!Array.isArray(d.items)||!same(d.page_num,1)||d.items.length>100) {
      counts.unsupported=1;return page;
    }
    counts.rows=d.items.length;
    const info=obj(d.goods_infos)&&Object.hasOwn(d.goods_infos,goods)?d.goods_infos[goods]:null;
    if(!obj(info)||!supplied(info.market_hash_name)) {counts.missing_name=1;return page;}
    if(info.market_hash_name!==name||supplied(info.goods_id)&&!same(info.goods_id,goods)||
       supplied(info.appid)&&!same(info.appid,730)||supplied(info.game)&&info.game!=='csgo'){
      counts.wrong_product=1;return page;
    }
    // Count collisions before filtering, so a contradictory second row
    // cannot accidentally leave a cheap first row available for selection.
    const assets=new Map(),orders=new Map();
    for(const x of d.items) {
      const a=identity(x?.asset_info?.assetid,true),o=identity(x?.id,false);
      if(a)assets.set(a,(assets.get(a)||0)+1);
      if(o)orders.set(o,(orders.get(o)||0)+1);
    }
    for(const x of d.items) {
      if(!obj(x)||!obj(x.asset_info)){counts.missing_asset++;continue;}
      const a=x.asset_info;
      if(!same(x.goods_id,goods)||!same(x.appid,730)||x.game!=='csgo'||
         supplied(a.goods_id)&&!same(a.goods_id,goods)||supplied(a.appid)&&!same(a.appid,730)||
         supplied(a.contextid)&&!same(a.contextid,2)||
         supplied(x.market_hash_name)&&x.market_hash_name!==name||
         supplied(a.market_hash_name)&&a.market_hash_name!==name) {
        counts.wrong_product++;continue;
      }
      const asset=identity(a.assetid,true),order=identity(x.id,false);
      const fen=BuffAudit.fen(x.price),wear=a.paintwear;
      let invalid=false;
      const reject=code=>{counts[code]++;invalid=true;};
      if(!asset)reject('missing_asset');
      if(!order)reject('missing_order');
      if(!fen)reject('bad_price');
      if(!inBand(wear,lo,hi))reject('bad_wear');
      const repeatedAsset=assets.get(asset)>1,repeatedOrder=orders.get(order)>1;
      if(repeatedAsset)counts.repeated_asset++;
      if(repeatedOrder)counts.repeated_order++;
      if(repeatedAsset||repeatedOrder)reject('duplicate_or_conflict');
      const issue=state(x);
      if(issue)reject(issue);
      if(typeof x.state==='number'||typeof x.state==='string'&&/^\d+$/.test(x.state))counts.opaque_state++;
      const flags=[a.has_tradable_cooldown,x.has_tradable_cooldown,a.tradable_cooldown,x.tradable_cooldown];
      if(flags.some(v=>supplied(v)&&!no(v))||
         [a.tradable_unfrozen_time,x.tradable_unfrozen_time].some(v=>supplied(v)&&!no(v))||
         [a.tradable_cooldown_text,x.tradable_cooldown_text].some(v=>supplied(v)&&
            !(typeof v==='string'&&/^(?:无冷却|无冷却期|可交易|可立即交易)$/.test(v.trim()))))reject('cooldown');
      else if(!no(a.has_tradable_cooldown))counts.cooldown_unknown++;
      const seller=obj(d.user_infos)&&typeof x.user_id==='string'&&Object.hasOwn(d.user_infos,x.user_id)?
        d.user_infos[x.user_id]:null;
      const own=[x.is_mine,x.is_self,x.is_my,x.is_owner,x.is_own,x.is_my_order,seller?.is_self,seller?.is_me];
      if(own.some(yes)||[d.current_user_id,d.my_user_id].some(v=>supplied(v)&&String(v)===String(x.user_id)))
        reject('own');
      else if(!own.some(no))counts.owner_unknown++;
      const methods=[x.supported_pay_channels,x.supported_pay_methods];
      if(methods.some(v=>Array.isArray(v)&&v.length===0))reject('payment_blocked');
      else if(!methods.every(v=>Array.isArray(v)&&v.length>0))counts.payment_unknown++;
      if(invalid)continue;
      const item=await alias('asset',asset);
      const key=await alias('sell-order',order);
      if(typeof item!=='string'||!item||typeof key!=='string'||!key||item===asset||key===order)
        throw Error('alias');
      rows.push({item,order:key,goods,family,fen,wear});
    }
    // No page can prove delivery, ownership, funding or post-protection availability.
    counts.conditional=rows.length;
    return page;
  }
  return {parse};
})();
if(typeof module!=='undefined')module.exports=AskSource;
