'use strict';
// Synthetic single-unit demand. No live navigation or deliberate sleep.
module.exports=(mode,x,m,j,i,n,t,start)=>{
  if(mode.startsWith("later_"))return require("./later_cases.js")(mode.slice(6),x,m,j,i,n,t,start);
  const next=n>=2, spare=i===5, target=i===4;
  x.num=1;x.real_num=0;
  x.price=((j<2?233:291)-i).toFixed(2);
  x.fee=(Math.ceil(Number(x.price)*1.5)/100).toFixed(2);
  if(spare && mode!=='backup')x.fee='0.00';
  x.state='progressing';
  if(mode!=='future' && (mode!=='mixed'||target||spare))x.expire_time=null;
  // The same B1 and B2. New orders at unchanged prices on the C and D reads.
  let born=next?start+1000:t+4000;
  if(!next){
    if(mode==='between')born=t+2000;
    if(mode==='msEdge')born=t+3299;
    if(mode==='msPass')born=t+3300;
    if(mode==='last'&&j===0)born=t+3000;
    if(mode==='firstAfter')born=t+6000;
    if(mode==='earlyRead')born=t+100;
  }
  if(mode==='stale')born=t-100000;
  let keep=['change','clockOnly','quantityOnly','noSignal','wrongClock'].includes(mode);
  if(next&&mode==='gap'&&n===2&&j===3&&target)keep=true;
  if(next&&mode==='decoy'&&!spare)keep=true;
  if(next&&mode==='backup'&&target&&j===2)keep=true;
  if(next&&keep)born=t+4000;
  if(next&&!keep)x.id+='_round_'+n;
  if(mode==='reuseID'&&n===3)x.id=x.id.replace('_round_3','');
  if(mode==='earlyRead'&&next)born=start+100;
  if(mode==='changedID'&&n===1&&target)x.id+='_substitute';
  if(mode==='mixed'&&!target&&!spare)born=t-100000;
  if(mode==='backup'&&spare)x.price='98.00',x.fee='1.47';
  if(mode==='lowD'&&n===3&&target)x.price='226.00',x.fee='3.39';
  if(mode==='badFee'&&n===3&&target)x.fee='0.00';
  if(mode==='sameShop'&&target)m.shop_id='synthshop_'+j+'_3';
  if(mode==='alias')m.user_id='other_'+x.user_id;
  if(mode==='wrongBuyer'&&next&&target)m.user_id='switch_'+x.user_id;
  if(mode==='wear'&&target&&n===2)x.specific=[{type:'wear',values:[0.01,0.04]}];
  if(mode==='frozen'&&target&&n===2)x.frozen_num=1,x.num=2;
  if(mode==='missing'&&target&&n===2)delete x.expire_time;
  if(mode==='oldC'&&n===2)born=t+4000;
  if(mode==='secondEdge'&&n===2)born=start+3000;
  x.created_at=mode==='earlyRead'||mode.startsWith('ms')?born:Math.floor(born/1000);
  x.updated_at=born;
  if(['change','quantityOnly','wrongClock'].includes(mode)){
    x.num=3;x.real_num=next?n-1:0;
  }
  if(next&&['change','clockOnly'].includes(mode))x.updated_at=start+1000;
  if(mode==='wrongClock'&&next)x.updated_at=start+9500;
  if(mode==='contradiction')x.updated_at=born-5000;
};
