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
const mode=process.argv[2]||'stable';
async function pass(n){
  let start=T+[0,0,60000,120000][n],s=start+(n===1?7100:500);
  const pages=[],rendered=[],profiles=proof.profiles();
  const thin=mode.startsWith('thin');
  for(const [j,g] of BuffAudit.sets[0].entries()){
    const user_infos={},items=[],values=[];
    for(let i=0;i<((j===2&&!thin)?6:5);i++){
      const u='fake_'+g+'_'+i, price=i===5?90:(j<2?260:300)-i;
      const merge=j===2&&i===4&&(
          mode==='shared'||mode==='thinFirst'||(mode==='thinC'&&n===2)||
          (mode==='thinD'&&n===3)||(mode==='thinB'&&n===1)||mode==='late'&&n===2);
      const shop='privateStore_'+j+'_'+(merge?3:i);
      user_infos[u]={user_id:u,shop_id:shop};
      if(mode==='legacy')delete user_infos[u].shop_id;
      if(mode==='profile'&&j===2&&i>=3&&i<=4)user_infos[u].user_id='other_account';
      if(mode==='partial'&&i===3)user_infos[u].shop_id='unknown';
      if(mode==='typed'&&j===2&&i>=3&&i<=4)user_infos[u].shop_id=i===3?4567:'4567';
      if(mode==='cross'&&i===4)user_infos[u].shop_id='one_across_titles';
      if(mode==='hidden'&&i===4)user_infos[u].shop_id=['0000','https://example.org','---','anonymous'][j];
      items.push({goods_id:g,appid:730,game:'csgo',num:2,real_num:1,frozen_num:0,
        user_id:u,id:'fakeOrder_'+g+'_'+i,price:price.toFixed(2),
        fee:(Math.ceil(price*15/10)/100).toFixed(2),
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
