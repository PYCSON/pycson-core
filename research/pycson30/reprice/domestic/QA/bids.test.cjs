'use strict';
// Generated data only. The fixtures go through both production parsers.
const test=require('node:test'),assert=require('node:assert/strict');
const audit=global.BuffAudit=require('../Panel/audit.js');
const {pair}=require('../Panel/observe.js');
const {prepare}=require('../Panel/bids.js');
const T=1800000000000;
async function fixture(change=()=>{},options={}){
  const ids=new Map();
  async function alias(kind,key){
    const k=kind+'|'+key;
    if(!ids.has(k))ids.set(k,(ids.size+1).toString(16).padStart(32,'0'));
    return ids.get(k);
  }
  const pages=[];
  for(const [j,g] of audit.sets[0].entries()){
    const items=[],user_infos={},stamp=[T+j*1000+50,T+j*1000+300,T+j*1000];
    for(let i=0;i<5;i++){
      const user_id='member_'+j+'_'+i;
      const r={id:'#order_'+j+'_'+i,user_id,price:(240-i).toFixed(2),goods_id:g,game:'csgo',appid:730,
        state_text:'求购中',state:'progressing',num:2,real_num:0,frozen_num:0,specific:[],
        pay_method:1,supported_pay_channels:['regular'],allow_tradable_cooldown:0,tradable_cooldown:0,
        created_at:T-90000,expire_time:T+900000,fee:(Math.ceil((240-i)*1.5)/100).toFixed(2)};
      const p={user_id,shop_id:'shop_'+j+'_'+i};
      change(r,p,j,i);
      if(r.user_id)user_infos[r.user_id]=p;
      items.push(r);
    }
    const raw=JSON.stringify({code:'OK',data:{items,page_num:1,user_infos}});
    const page=await audit.parse(raw,g,stamp,alias);
    page.paired=await pair.bind(raw,alias,stamp,true,true);
    const mode=options.mode||'supply';
    const dom={values:items.map(r=>[audit.fen(r.price),Math.max(0,r.num-r.real_num-r.frozen_num)]).reverse()};
    if(mode!=='price_only'){
      dom.resource=true;
      dom.orderKeys=items.map(r=>r.id).reverse();
      if(mode==='supply'){
        dom.actions=items.map((r,i)=>({oid:r.id,buyer:user_infos[r.user_id]?.user_id,
          own:!!options.own?.(j,i)})).reverse();
        dom.templateStatus=options.template||'matches_archive';
      }
    }
    options.dom?.(dom,j);
    await pair.reconcile(page,dom,alias);
    pages.push(page);
  }
  return pages;
}
test('four in-order products, full strict and raw coverage, no aliases in exported diagnostics',async()=>{
  const p=await fixture();
  const before=JSON.stringify(p);
  const {books,counts,rawBooks}=prepare(p);
  assert.equal(JSON.stringify(p),before);
  assert.deepEqual(counts.map(c=>c.strictGroups),[5,5,5,5]);
  assert.equal(new Set(rawBooks.flat().map(r=>r.group)).size,20);
  assert.ok(books.flat().every(r=>r.strict&&r.range===null&&Number.isInteger(r.fen)));
  assert.ok(counts.flatMap(c=>Object.values(c)).every(Number.isSafeInteger));
  assert.doesNotMatch(JSON.stringify(counts),/member_|shop_|order_|[0-9a-f]{32}/);
  assert.throws(()=>prepare(p.slice(0,3)),/bid_pages/);
  assert.throws(()=>prepare(p.slice().reverse()),/bid_page/);
  assert.throws(()=>prepare(p,T),/bid_stop/);
});
test('different nested ID with zero real quantity and null expiry is conditional only',async()=>{
  for(const mode of ['supply','price_only','keyed']){
    const result=prepare(await fixture((r,p)=>{p.user_id='nested_'+r.user_id;r.expire_time=null;},{mode}));
    for(const c of result.counts){
      assert.equal(c.groups,5);assert.equal(c.profileMismatch,5);assert.equal(c.strictGroups,0);
      assert.equal(c.nullExpiry,5);assert.equal(c.zeroRealPositive,5);
    }
  }
});
test('unknown terms, ambiguous wear, cold quantity and inactive listings relax only for the upper bound',async()=>{
  const x=prepare(await fixture((r,p,j,i)=>{
    if(i===0)r.specific=[{type:'pattern',values:[1]}];
    if(i===1)r.specific=[{type:'wear',values:[0.2,0.1]}];
    if(i===2)r.real_num=r.num;
    if(i===3)r.frozen_num=1;
    if(i===4)r.state='cancelled';
  }));
  assert.equal(x.books.flat().length,0);
  assert.equal(x.rawBooks.flat().length,20);
  assert.ok(x.rawBooks.flat().every(r=>r.range===null));
  assert.equal(x.counts[0].ambiguousTerms,2);
  assert.equal(x.counts[0].quantityGap,2);
});
test('same shop and cross-product account merge without dropping lower complete orders',async()=>{
  const x=prepare(await fixture((r,p,j,i)=>{
    if(i===0){p.shop_id='shared_shop';r.specific=[{type:'wear',values:['0.15','0.21']}];r.fee='0.00';}
    if(i===1)p.shop_id='shared_shop';
    if(i===2){p.user_id=r.user_id='global_person';p.shop_id='global_shop';}
  }));
  assert.equal(x.books[0][0].group,x.books[0][1].group);
  assert.equal(x.books[0][2].group,x.books[3][2].group);
  assert.equal(x.books[0][0].strict,false);
  assert.equal(x.books[0][1].strict,true);
  assert.deepEqual(x.books[0][0].range,[.15,.21]);
  assert.equal(x.books[0][1].range,null);
  assert.equal(x.counts[0].groups,4);
  assert.equal(x.counts[0].strictGroups,4);
  assert.equal(x.rawBooks[0][0].fen,24000);
});
test('conflicts across products, profiles, roles and stores cannot add a group',async()=>{
  for(const mode of ['split','shared','chain','store','oid']){
    const x=prepare(await fixture((r,p,j,i)=>{
      if(j>1||i!==0)return;
      if(mode==='split')r.user_id='same_outer';
      if(mode==='shared')p.user_id='same_profile';
      if(mode==='chain')p.user_id=j?'member_0_0':'inner_0';
      if(mode==='store')r.user_id=p.user_id='same_outer';
      if(mode==='oid')r.id='#same_order';
    }));
    assert.deepEqual(x.counts.map(c=>c.groups),[4,4,5,5],mode);
    assert.equal(x.rawBooks.flat().length,20);
  }
});
test('cancel action excludes the entire connected shop',async()=>{
  const x=prepare(await fixture((r,p,j,i)=>{if(i===0)p.shop_id='mine_shared';},
                              {own:(j,i)=>j===0&&i===0}));
  assert.deepEqual(x.counts.map(c=>c.groups),[4,4,4,4]);
  assert.equal(x.counts[0].ownRows,1);
  assert.equal(x.rawBooks[0].length,5);
});
test('anonymous and invalid identifiers are isolated in the per-row upper bound',async()=>{
  const p=await fixture((r,m,j,i)=>{
    if(i===0)delete r.user_id;
    if(i===1)r.user_id=null;
    if(i===2)r.user_id=' ';
    if(i===3)r.user_id=321;
    if(i===4)r.user_id='anonymous';
  },{mode:'price_only'});
  const x=prepare(p);
  assert.equal(x.books.flat().length,0);
  for(const k of ['uidMissing','uidNull','uidBlank','uidType','uidInvalid'])assert.equal(x.counts[0][k],1);
  assert.equal(x.rawBooks.flat().length,20);
});
test('raw prices survive missing DOM and time evidence, malformed prices never pass',async()=>{
  const p=await fixture((r,m,j,i)=>{if(j===0&&i===0)r.price='oops';});
  p[1].screen={kind:'time_unbound'};
  p[2].paired[0].shown=4;
  const x=prepare(p);
  assert.deepEqual(x.counts.map(c=>c.rawRows),[4,5,5,5]);
  assert.deepEqual(x.counts.map(c=>c.groups),[0,0,0,5]);
});
test('weak fields never give strict credit or misprice a stronger lower quote',async()=>{
  const x=prepare(await fixture((r,m,j,i)=>{
    if(i===0)delete m.shop_id;
    if(i===1)r.supported_pay_channels=[];
    if(i===2)delete r.tradable_cooldown;
    if(i===3)r.fee='0.00';
    if(i===4)r.expire_time=null;
  }));
  assert.deepEqual(x.counts.map(c=>c.groups),[5,5,5,5]);
  assert.deepEqual(x.counts.map(c=>c.strictGroups),[0,0,0,0]);
});
test('strict requires a supported display model, not a price match or a label alone',async()=>{
  for(const o of [{mode:'price_only'},{mode:'keyed'},{template:'absent'},{template:'unknown'}]){
    const x=prepare(await fixture(()=>{},o));
    assert.equal(x.counts[0].groups,5);
    assert.equal(x.counts[0].strictGroups,0);
  }
  const y=prepare(await fixture((r,m,j,i)=>{if(i===0){r.num=4;r.real_num=1;}},{template:'absent'}));
  assert.equal(y.counts[0].strictGroups,5);
});
test('early page expiration, unknown dates, impossible birth and clock breaks are never rescued',async()=>{
  const p=await fixture((r,m,j,i)=>{
    if(i===0)r.expire_time=T+34000;
    if(i===1)delete r.expire_time;
    if(i===2)r.created_at=T+40000;
    if(i===3)r.expire_time=T+6000;
  });
  const x=prepare(p,T+4000);
  assert.deepEqual(x.counts.map(c=>c.strictGroups),[1,1,1,1]);
  p[0].stamp[2]+=3000;
  assert.equal(prepare(p).books.flat().length,0);
  assert.equal(prepare(p).rawBooks.flat().length,20);
});
test('tied prices with unequal quantities cannot identify the correct row in price-only mode',async()=>{
  const x=prepare(await fixture((r,m,j,i)=>{if(i===1){r.price='240.00';r.num=3;}},{mode:'price_only'}));
  assert.equal(x.counts[0].groups,3);
  assert.equal(x.counts[0].quantityGap,2);
});
