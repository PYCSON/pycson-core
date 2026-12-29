'use strict';
// Synthetic prices only. Feed the same data to the JS response and DOM parsers.
module.exports=(name,x,m,j,i,n,t)=>{
  const next=n>=2, last=n===3;
  x.updated_at=t-40000;
  x.state='progressing';
  x.num=1;x.real_num=0;
  const optional=i>=4;
  if(optional)x.expire_time=null;
  let price=(j<2?23300:29100)-i*100;
  let spare=false;
  if(name==='changed'&&i===4&&next)x.id+='_move_'+n;
  if(name==='cheap' || name==='cheapOnce'){
    spare=true;
    if(i===4&&next)x.id+='_new_'+(name==='cheap'?n:2);
    if(i===5)price=3000;
  }
  if(name==='alias')m.user_id='other_'+x.user_id;
  if(name==='feeEdge'){
    // Rounding step on both Gallery pages. The tower of four explicit
    // offers above these ensures only the fourth post-removal rank changes.
    spare=j<2;
    if(optional)price=j<2?(i===4?20306:20305):24284;
  }
  if(name==='allFacts')x.expire_time=null;
  if(name==='noNull')x.expire_time=t/1000+3600;
  if(name==='atC'&&i===4&&n===2)price=17000;
  if(name==='atD'&&i===4&&last)price=17000;
  if(name==='between'&&i===4&&last)price=22600;
  if(name==='missing'&&i===4&&last&&j===2)delete x.expire_time;
  if(name==='badFee'&&last&&j===3&&i===4){spare=true;price=17600;}
  if(name==='dupShop'&&last&&j===2&&i===4)m.shop_id='synthshop_'+j+'_3';
  if(name==='invalidQuantity'&&i===4&&n===2&&j===3){x.num=2;x.frozen_num=1;}
  if(name==='switch'&&i===4&&n===2){
    x.id+='_replaced';x.expire_time=t/1000+3600;
  }
  if(name==='lowSecond'&&last)price=[24600,24100,23200,23100,23000,22000][i];
  if(name==='lowThird'&&last)price=[24600,24100,24000,22500,22400,21000][i];
  if(name==='lowFloor'&&last&&j===0)price=[15000,13500,11700,8800,8600,8200][i];
  if(name==='lowFloor'&&last&&j!==0)price+=7400;
  if(name==='tooHeavy'&&j===2&&last){
    // Extra wide-only row raises the visible third, not eligible here.
    price=[140000,130000,118000,99000,88000,71000][i];
  }
  x.price=(price/100).toFixed(2);
  x.fee=(Math.ceil(price*15/1000)/100).toFixed(2);
  if(i===5&&(!spare || name==='badFee'))x.fee='0.00';
};
