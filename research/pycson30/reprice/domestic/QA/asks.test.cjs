'use strict';
// Invented listings only. No responses, identifiers or account details from the market.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {createHmac}=require('node:crypto');
global.BuffAudit=require('../Panel/audit.js');
const source=require('../Panel/asks.js');
const stamp=[1800000000400,1800000000550,1800000000000];
const alias=(kind,v)=>createHmac('sha256','only-a-test').update(kind+'|'+v).digest('hex').slice(0,32);
const titles=new Map([
  [968295,['UMP-45 | Neo-Noir (Field-Tested)','0.32072312312312312',0]],
  [968412,['UMP-45 | Neo-Noir (Well-Worn)','0.4072312312312312',0]],
  [968366,['UMP-45 | Neo-Noir (Battle-Scarred)','0.5072312312312312',0]],
  [773704,['AUG | Death by Puppy (Field-Tested)','0.162312312312312',1]]
]);
function body(g=968412,n=1) {
  const [kind,wear]=titles.get(g);
  const data={page_num:1,goods_infos:{[g]:{appid:730,goods_id:g,game:'csgo',market_hash_name:'StatTrak™ '+kind}},
    items:Array.from({length:n},(_,i)=>({goods_id:g,appid:730,game:'csgo',id:'T_synth_'+i,
        asset_info:{assetid:String(83000000000+i),appid:730,contextid:2,goods_id:g,paintwear:wear,
          has_tradable_cooldown:false,tradable_unfrozen_time:null},
        state:1,state_text:'在售',price:'25.61',user_id:'synth_seller',supported_pay_channels:['card'],
        supported_pay_methods:[1],description:'SYNTHETIC_UNPUBLISHABLE'}))};
  return {code:'OK',data};
}
const read=(b,g=968412)=>source.parse(JSON.stringify(b),g,stamp,alias);
test('maps four exact products, preserves wear and never exports raw item/account identifiers',async()=>{
  for(const [g,[,wear,family]] of titles){
    const d=await read(body(g),g);
    assert.deepEqual(d.rows,[{item:alias('asset','83000000000'),order:alias('sell-order','T_synth_0'),goods:g,family,fen:2561,wear}]);
    assert.deepEqual(d.stamp,stamp);
    assert.equal(d.counts.conditional,1);
    assert.equal(d.counts.owner_unknown,1);
    assert.equal(d.counts.verified,0);
    assert.ok(Object.values(d.counts).every(Number.isSafeInteger));
    assert.doesNotMatch(JSON.stringify(d),/synth|SYNTHETIC|83000000000/);
  }
});
test('missing metadata, unrecognized shape and product mismatches get fixed aggregate diagnostics',async()=>{
  for(const [key,edit] of [
    ['missing_name',d=>delete d.goods_infos],['wrong_product',d=>d.goods_infos[968412].market_hash_name='Other'],
    ['unsupported',d=>d.items={}],['unsupported',d=>d.page_num=2],['unsupported',d=>d.items=Array(101).fill(null)],
    ['wrong_product',d=>d.items[0].goods_id=773704],['wrong_product',d=>d.items[0].asset_info.appid=99],
    ['wrong_product',d=>d.items[0].asset_info.contextid=6],['missing_asset',d=>delete d.items[0].asset_info],
    ['wrong_product',d=>d.items[0].game='dota2']]){
      const b=body();edit(b.data);
      const result=await read(b);
      assert.equal(result.rows.length,0);assert.equal(result.counts[key],1);
  }
});
test('state, ownership, payment and cooldown block contradictory or unusable offers',async()=>{
  for(const [key,edit] of [
    ['unknown_state',x=>delete x.state_text],['inactive',x=>x.state_text='已售出'],
    ['state_conflict',x=>x.state='CANCELLED'],['state_conflict',x=>x.is_sold=true],
    ['state_conflict',x=>x.can_buy=false],['state_conflict',x=>x.asset_info.tradable=false],
    ['cooldown',x=>x.asset_info.has_tradable_cooldown=true],['cooldown',x=>x.tradable_cooldown=1],
    ['cooldown',x=>x.asset_info.tradable_cooldown_text='不可交易'],
    ['cooldown',x=>x.asset_info.tradable_unfrozen_time=1800009000],
    ['payment_blocked',x=>x.supported_pay_methods=[]],['own',x=>x.is_mine=1],
    ['own',(x,d)=>d.my_user_id=x.user_id],['own',(x,d)=>d.user_infos={[x.user_id]:{is_me:true}}]]) {
    const b=body();edit(b.data.items[0],b.data);const r=await read(b);
    assert.equal(r.counts[key],1,key);assert.deepEqual(r.rows,[]);
  }
});
test('neither opaque codes nor absent fields are affirmative proof',async()=>{
  const b=body(),x=b.data.items[0];x.state='SELLING';delete x.state_text;
  delete x.asset_info.has_tradable_cooldown;delete x.supported_pay_methods;
  const r=await read(b);
  for(const k of ['cooldown_unknown','owner_unknown','payment_unknown','conditional'])assert.equal(r.counts[k],1);
  assert.equal(r.rows.length,1);assert.equal(r.counts.verified,0);
});
test('prices, decimal wear, asset and order IDs fail closed',async()=>{
  for(const [key,bad,field] of [
    ['bad_price',['1.123','0','1e2',1.0,'','-1',null],'price'],
    ['bad_wear',['0.3799999999999999999','0.45','.41','0.41e0',1.0,null],'paintwear'],
    ['missing_asset',['M123','0001',0,Number.MAX_SAFE_INTEGER+1,[],'18446744073709551616'],'assetid'],
    ['missing_order',['0','unknown','--','',{},null,Number.MAX_SAFE_INTEGER+1],'id']]){
    for(const v of bad){
      const b=body(),x=b.data.items[0];(['assetid','paintwear'].includes(field)?x.asset_info:x)[field]=v;
      const r=await read(b);assert.equal(r.counts[key],1);assert.equal(r.rows.length,0);
    }
  }
  for(const wear of ['0.38','0.449999999999999999999']){
    const b=body();b.data.items[0].asset_info.paintwear=wear;
    assert.equal((await read(b)).rows[0].wear,wear);
  }
});
test('collisions are excluded before any tempting lower price is considered',async()=>{
  const b=body(968412,5),x=b.data.items;
  x[1].asset_info.assetid=Number(x[0].asset_info.assetid);x[1].price='0.40';
  x[2].id=x[3].id;x[2].asset_info.paintwear=null;
  const r=await read(b);assert.equal(r.rows.length,1);
  assert.equal(r.counts.duplicate_or_conflict,4);assert.equal(r.counts.bad_wear,1);
  assert.equal(r.rows[0].item,alias('asset',x[4].asset_info.assetid));
});
test('refusal, invalid timestamp and alias leaks stop locally',async()=>{
  await assert.rejects(source.parse('not data',968412,stamp,alias),/body/);
  await assert.rejects(read({code:'LOGIN_REQUIRED'}),/refused/);
  await assert.rejects(read(body(),1),/wrong_product/);
  await assert.rejects(source.parse('{}',968412,[3,2,1],alias),/clock/);
  await assert.rejects(source.parse(JSON.stringify(body()),968412,stamp,(_,v)=>v),/alias/);
});
