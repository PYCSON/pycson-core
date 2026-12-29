'use strict';
// Synthetic only. A background refresh and a buyer refresh differ solely
// in their unreported cause, which deliberately cannot enter the payload.
module.exports=(mode,x,m,j,i,n,t,start)=>{
 const focus=j===2&&i===4,step=Math.max(0,n-1);
 const pulse=['server','buyer'].includes(mode);
 const target=pulse||focus;
 x.state='progressing';x.num=1;x.real_num=0;x.expire_time=null;
 x.created_at=t+(['nine','lost'].includes(mode)?3220:4100)+i*11;
 if(step&&(!target||mode==='new'||mode==='newOld'||mode==='newOther')){
    x.id+='_next_'+n;
    if(!focus||mode!=='newOld')x.created_at=start+1210+i*11;
 }
 x.updated_at=step?start+1610+i*11:x.created_at;
 const move=focus&&!pulse&&!['new','tick','newOld','newOther'].includes(mode);
 x.price=(i===5?134:(j<2?216:284)-i+(move?(mode==='up'?2:-2)*step:0)).toFixed(2);
 // Under the hypothetical last-write model, fold latent events into the
 // two published fields. Events themselves never enter the response.
 if(step&&(pulse||(focus&&['editIn','editBefore'].includes(mode)))){
    const last=start+1610+i*11;
    const old=pulse?Number(x.price):284-i-2*(step-1);
    let events;
    if(pulse)events=[{at:last,actor:mode,op:'refresh'}];
    else if(mode==='editIn')events=[{at:last,actor:'buyer',op:'edit',price:old-2}];
    else events=[{at:start-6000,actor:'buyer',op:'edit',price:old-2},
                 {at:last,actor:'server',op:'refresh'}];
    const state=events.reduce((s,e)=>({p:e.op==='edit'?e.price:s.p,at:e.at}),{p:old});
    x.price=state.p.toFixed(2);x.updated_at=state.at;
 }
 x.fee=(Math.ceil(Number(x.price)*1.5)/100).toFixed(2);
 if(mode==='thin'&&j===2&&i===5)x.fee='0.00';
 if(mode==='mixed'&&i<3)x.expire_time=t/1000+3600;
 if(mode==='merge'&&j===2&&i===4)m.shop_id='synthshop_2_3';
 if(mode==='recycled'&&focus&&n===2)x.id+='_C',x.created_at=start+1300;
 if(mode==='recycled'&&focus&&n===3)x.created_at=start+1300;
 if(mode==='shortPage'&&j===0&&i>=4)x.state='cancelled';
 if(mode==='oldFirst'&&j===0&&i>=4)x.created_at=x.updated_at=t+900;
 if(mode==='oneSecond')x.created_at=x.updated_at=(t+4000)/1000;
 if(mode==='beforeQuote')x.created_at=x.updated_at=t+1000;
 if(mode==='feeFirst'&&j===3&&i>=4)x.fee='0.00';
 if(mode==='firstFrozen'&&j===3&&i>=4)x.frozen_num=1,x.num=2;
 if(mode==='sameShop'&&i>=4)m.shop_id='synthshop_'+j+'_3';
 if(mode==='lowFirst')x.price='16.00',x.fee='0.24';
 if(mode==='newBatch'&&j===3&&i===4)x.specific=[{type:'wear',values:[0.02,0.035]}];
 if(n===1&&j===0&&i>=4){
   if(mode==='b2fee')x.fee='0.00';
   if(mode==='b2id')x.id+='_other';
   if(mode==='b2frozen')x.frozen_num=1,x.num=2;
   if(mode==='b2terms')x.supported_pay_channels=['other'];
   if(mode==='b2price')x.price='130.00',x.fee='1.95';
 }
 if(!focus||!step)return;
 if(mode==='oldD'&&n===3)x.updated_at=t+113001;
 if(n!==2)return;
 if(mode==='fee')x.fee='0.00';
 if(mode==='shop'||mode==='newOther')m.shop_id+='_swap';
 if(mode==='early')x.updated_at=t+54000;
 if(mode==='edge')x.updated_at=start;
 if(mode==='missing')delete x.updated_at;
 if(mode==='channel')x.supported_pay_channels=['other'];
 if(mode==='cool')x.allow_tradable_cooldown=1;
 if(mode==='born')x.created_at=t+4900;
 if(mode==='frozen')x.num=2,x.frozen_num=1;
 if(mode==='condition')x.specific=[{type:'wear',values:[0.02,0.035]}];
 if(mode==='otherType')x.num='1';
};
