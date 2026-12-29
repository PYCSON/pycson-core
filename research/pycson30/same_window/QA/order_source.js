'use strict';
// Offline: synthetic response + rendered price/count pairs through the production parsers.
global.BuffAudit=require('../Panel/audit.js');
const proof=require('../Panel/observe.js');
const T=1800000000000,keys=new Map();
async function alias(kind,v){
  const k=kind+'|'+v;
  if(!keys.has(k))keys.set(k,(keys.size+1).toString(16).padStart(32,'0'));
  return keys.get(k);
}
const mode=process.argv[2]||'exact';
async function pass(n){
  let start=T+[0,0,60000,120000][n],s=start+(n===1?7100:500);
  const pages=[],rendered=[],profiles=proof.profiles();
  for(const [j,g] of BuffAudit.sets[0].entries()){
    const user_infos={},items=[];
    for(let i=0;i<(j===2?7:5);i++){
      const uid=i===5?3:i;
      const u='fake_'+g+'_'+uid,price=i===6?110:i===5?296:(j<2?235:300)-i;
      user_infos[u]={user_id:u,shop_id:'mockshop_'+j+'_'+uid};
      const v=i===5?2:1;
      items.push({goods_id:g,appid:730,game:'csgo',num:2*v,real_num:v,frozen_num:0,
        user_id:u,id:'fakeOrder_'+g+'_'+i,price:price.toFixed(2),
        fee:(Math.ceil(price*15/10)/100).toFixed(2),
        state_text:'求购中',state:'active',specific:[],created_at:T/1000-100,
        expire_time:T/1000+3600,pay_method:1,supported_pay_channels:['regular'],
        allow_tradable_cooldown:0,tradable_cooldown:0});
    }
    const trial=j===2&&n===2;
    if(trial&&mode==='frozen')Object.assign(items[4],{num:9,real_num:3,frozen_num:1});
    if(trial&&['moves','total','unfilled'].includes(mode))items[5].real_num=1;
    if(mode==='zeroFields'){
      for(const item of items){
        user_infos[item.user_id].user_id='nested_'+item.user_id;
        item.real_num=0;item.expire_time=null;
      }
    }
    const raw=JSON.stringify({code:'OK',data:{page_num:1,items,user_infos}});
    profiles.add(raw);
    const p=await BuffAudit.parse(raw,g,[s,s+100,Math.floor(s/1000)*1000],alias);
    p.paired=await proof.pair.bind(raw,alias,p.stamp);
    const dom={values:items.map(r=>[Number(r.price)*100,r.real_num]),orderKeys:items.map(r=>r.id),resource:true};
    if(mode==='zeroFields')items.forEach((r,i)=>dom.values[i][1]=r.num);
    if(trial){
      if(mode==='total')dom.values[5][1]=4;
      if(mode==='unfilled')dom.values[5][1]=3;
      if(mode==='price')dom.orderKeys.fill(null);
      if(mode==='partial')dom.orderKeys[4]=null;
      if(mode==='stale')dom.resource=false;
      if(mode==='conflict')dom.orderKeys[4]+='x';
      if(mode==='duplicate')dom.orderKeys[4]=dom.orderKeys[5];
      if(mode==='wrongPrice')[dom.orderKeys[4],dom.orderKeys[6]]=[dom.orderKeys[6],dom.orderKeys[4]];
      if(mode==='swapped')[dom.values[4],dom.values[5]]=[dom.values[5],dom.values[4]];
      if(mode==='frozen')dom.values[4][1]=5;
      if(mode==='zero')dom.values[4][1]=0;
    }
    dom.values.reverse();dom.orderKeys.reverse();
    if(mode==='legacy'||mode==='baseline'&&trial){
      rendered.push(proof.quantities(p.diagnostic.rows,dom));
      proof.pair.display(p,dom);
    }else rendered.push(await proof.pair.reconcile(p,dom,alias));
    pages.push(p);s+=1200;
  }
  return {record:{format:'pycson.buff.passive.1',reason:'complete',start,stop:s-1050,pages,execution_verified:false},
    profiles:profiles.summary(),rendered};
}
(async()=>{const a=[];for(let i=0;i<4;i++)a.push(await pass(i));console.log(JSON.stringify(a))})();
