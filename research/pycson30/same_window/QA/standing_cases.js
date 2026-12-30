// Generated rows only. The first five accounts share no shops.
module.exports=function(k,x,items,j,i,n,T){
  x.created_at=(T-90000)/1000;
  x.updated_at=T-90000;
  x.id='#trade_'+x.goods_id+'_'+i;
  const primary=3,backup=5;
  const price=j<2?233:291;
  x.price=(price-i).toFixed(2);
  if(i===backup){
    x.user_id=items[k==='leader'?0:primary].user_id;
    x.price=(k==='cheap'?110:price-7).toFixed(2);
    if(k.startsWith('edge'))x.price=((price*100-(k==='edgeDown'&&j===0?3469:3468))/100).toFixed(2);
    if(k==='late'&&n===0)x.frozen_num=1,x.num=2;
    if(k==='swap'&&n>=2)x.id+='_relist';
    if(k==='gap'&&n===1)x.id+='_gap';
    if(k==='wear')x.specific=[{type:'wear',values:[.15,.16]}];
    if(k==='repriced'&&n>=2)x.price=(price-8).toFixed(2);
    if(k==='zero'&&n>=2)x.real_num=x.num;
    if(k==='null'&&n>=2)x.expire_time=null;
  }
  // Leave an apparently good replacement with the same owner in the live
  // book even when the original order cannot qualify for the frozen test.
  if(i===primary && !['keep','badlater'].includes(k) && n>=(k==='early'?1:k==='last'?3:2))x.id+='_new';
  if(i===0&&n>=2)x.id+='_gone';
  if((k==='cheap'||k.startsWith('edge'))&&i===4)x.price='150.00';
  x.fee=(Math.ceil(Number(x.price)*1.5)/100).toFixed(2);
  if(k==='fee'&&i===backup&&n>=2)x.fee='0.00';
  if((k==='badfirst'||(k==='badlater'&&n>=2))&&i===primary)x.fee='0.00';
};
