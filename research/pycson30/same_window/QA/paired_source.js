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
async function pass(n){
  let start=T+[0,0,60000,120000][n],s=start+(n===1?7100:500);
  const pages=[],rendered=[],profiles=proof.profiles();
  for(const [j,g] of BuffAudit.sets[0].entries()){
    const user_infos={},items=[],values=[];
    for(const higher of j<2?[true,false]:[false])for(let i=0;i<5;i++){
      const u='fake_'+g+'_'+i, price=(higher?380:j<2?165:300)-i-(n===2?1:0);
      user_infos[u]={user_id:u};
      items.push({goods_id:g,appid:730,game:'csgo',num:1,real_num:1,frozen_num:0,
        user_id:u,id:'fakeOrder_'+g+'_'+i+'_'+Number(higher),price:price.toFixed(2),
        fee:higher?'0.00':(Math.ceil(price*15/10)/100).toFixed(2),
        state_text:'求购中',state:'active',specific:[],created_at:T/1000-100,
        expire_time:T/1000+3600,pay_method:1,supported_pay_channels:['regular'],
        allow_tradable_cooldown:0,tradable_cooldown:0});
      values.push([price*100,1]);
    }
    const raw=JSON.stringify({code:'OK',data:{page_num:1,items,user_infos}});
    profiles.add(raw);
    const p=await BuffAudit.parse(raw,g,[s,s+100,Math.floor(s/1000)*1000],alias);
    p.paired=await proof.pair.bind(raw,alias);
    rendered.push(proof.quantities(p.diagnostic.rows,{values}));
    proof.pair.display(p,{values});pages.push(p);s+=1200;
  }
  return {record:{format:'pycson.buff.passive.1',reason:'complete',start,stop:s-1050,pages,execution_verified:false},
    profiles:profiles.summary(),rendered};
}
(async()=>{const a=[];for(let i=0;i<4;i++)a.push(await pass(i));console.log(JSON.stringify(a))})();
