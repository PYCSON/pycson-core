'use strict';
// Offline scenario inputs only. No market observations.
module.exports=(mode,x,m,j,i,n,t,start)=>{
 if(mode.startsWith("span_"))return require("./span_cases.js")(mode.slice(5),x,m,j,i,n,t,start);
 const step=Math.max(0,n-1),focus=j===2&&i===4;
 x.state='progressing'; x.num=3; x.real_num=step;
 const born=['nine','lost'].includes(mode)?-100000:4000;
 x.created_at=t+born;
 x.updated_at=t+[born,born,50000,105000][n];
 x.price=((j<2?233:291)-i).toFixed(2);
 if(i===5&&mode==='backup')x.price='30.00';
 x.fee=(Math.ceil(Number(x.price)*1.5)/100).toFixed(2);
 if(i===5&&mode!=='backup')x.fee='0.00';
 if(mode!=='future' && (mode!=='mixed'||i>=4))x.expire_time=null;
 if(mode==='backup'&&focus&&step)x.real_num=0;
 if(mode==='stampOnly'||mode==='unit') x.real_num=0;
 if(mode==='unit') x.num=1;
 if(mode==='two'){x.num=2;x.real_num=Math.min(1,step);}
 if(mode==='countOnly')x.updated_at=t+born;
 if(mode==='early'&&step)x.updated_at=t+(step===1?40000:90000);
 if(mode==='inside'&&step)x.updated_at=start+1000;
 if(mode==='replaced'&&focus&&step)x.id+='_other';
 if(mode==='fee'&&focus&&step)x.fee='0.00';
 if(mode==='terms'&&focus&&step)x.specific=[{type:'wear',values:[0.01,0.04]}];
 if(mode==='frozen'&&focus&&step)x.frozen_num=1;
 if(mode==='reprice'&&focus&&step)x.price='280.00',x.fee='4.20';
 if(mode==='merge'&&i===4)m.shop_id='synthshop_'+j+'_3';
 if(mode==='total'&&focus&&step)x.num=4;
 if(mode==='reverse'&&focus&&step===2)x.real_num=0;
 if(mode==='missing'&&focus&&step)delete x.updated_at;
 if(mode==='noRescue'&&focus&&step===1)x.updated_at=t+41000;
};
