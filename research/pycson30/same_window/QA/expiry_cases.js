'use strict';
// Synthetic probes. No extra live field is assumed to exist.
module.exports=(mode,x,m,j,i,n,t)=>{
  if(mode.startsWith('exit_'))return require('./exit_cases.js')(mode.slice(5),x,m,j,i,n,t);
  x.updated_at=t-40000;
  x.state='progressing';
  x.pay_expire_timeout=3600;
  x.pay_method_text='synthetic';
  x.num=1;
  x.real_num=0;
  x.price=((j<2?233:291)-i).toFixed(2);
  x.fee=(Math.ceil(Number(x.price)*1.5)/100).toFixed(2);
  if(i===5){
    // Extra row keeps the broad visibility check possible, not the field gate.
    if(mode!=='rotatingBuyer'||n!==2)x.fee='0.00';
    return;
  }
  if(mode==='future')return;
  if(i!==4&&!['allNull','aliasAll','oneShort'].includes(mode)){
    if(mode==='falsified'&&n===3&&i===1)x.order_source='api';
    if(mode==='ttlFalsified'&&n===3&&i===1)x.never_expires=true;
    return;
  }
  x.expire_time=null;
  if(mode==='aliasAll'||mode==='alias')m.user_id='p_'+x.user_id;
  if(mode==='oneShort'&&j===3&&i===4&&n===2)x.fee='0.00';
  if(mode==='rotatingBuyer'&&n===2)x.fee='0.00';
  if(mode==='missing')delete x.expire_time;
  if(mode==='zero')x.expire_time=0;
  if(mode==='string')x.expire_time='null';
  if(mode==='blank')x.expire_time=' ';
  if(mode==='near')x.expire_time=t+n*60000+15000;
  if(mode==='rotate'&&n>=2)x.id+='_new_'+n;
  if(mode==='rotateC'&&n>=2)x.id+='_second';
  if(mode==='freeC'&&n===2){x.id+='_other';x.expire_time=t/1000+3600;}
  if(mode==='conflictB'&&n===1)x.id+='_other';
  if(mode==='shop'&&n===3)m.shop_id='synthshop_'+j+'_3';
  if(mode==='sameShop')m.shop_id='synthshop_'+j+'_3';
  if(mode==='wear'&&n===2)x.specific=[{type:'wear',values:[0.01,0.02]}];
  if(mode==='frozen'&&n===2){x.num=3;x.frozen_num=1;}
  if(mode==='fee'&&n===2)x.fee='0.00';
  if(mode==='payment'&&n===2)x.supported_pay_channels=[];
  if(mode==='proxyDistinct')x.pay_method_text='synthetic-other';
  if(['api','falsified','late','conflict'].includes(mode)&&
      !(mode==='late'&&n===0))x.order_source='api';
  if(mode==='conflict')x.is_api=false;
  if(['ttl','ttlFalsified'].includes(mode))x.never_expires=true;
  if(mode==='typed')x.never_expires='true';
  if(mode==='irrelevant'){
    x.payload={is_api:true,never_expires:true,private:'DO_NOT_KEEP'};
    m.is_api=true;
    x.secretSource='DO_NOT_KEEP';
    x.optionalExpiry='DO_NOT_KEEP';
    x.note='api never_expires';
  }
  if(mode==='legacy'||mode==='partial')x.order_source='api';
};
