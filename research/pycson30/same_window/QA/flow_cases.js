'use strict';
// Real parser, artificial responses. No page visits. The optional spare order
// is cheap enough to keep the test running when one original is blocked.
module.exports=function(mode,x,m,j,i,n,t){
  if(i===5){
    x.price=((j<2?233:291)-6).toFixed(2);
    x.fee=(Math.ceil(Number(x.price)*1.5)/100).toFixed(2);
    return;
  }
  const k=Math.max(0,n-1);
  const target=i===4;
  if(mode==='alias')m.user_id='nested_'+x.user_id;
  if(mode.startsWith('null'))x.expire_time=null;
  if(mode==='nullAlias')m.user_id='mapped_'+x.user_id;
  x.num=3;
  x.real_num=k;
  if(n>=2)x.updated_at=t;
  if(mode==='one'){x.num=1;x.real_num=0;}
  if(mode==='depleted'){x.real_num=2;}
  if(mode==='two'||mode==='rollback'||mode==='mixed'&&target){
    x.num=2;
    x.real_num=mode==='two'?Math.min(1,k):Number(k===1);
  }
  if(mode==='mixed'&&i===0){x.num=1;x.real_num=0;}
  if(mode==='readOnly'){x.real_num=0;}
  if(mode==='reverseFirst')x.real_num=Number(k!==1);
  if(mode==='nullOnce'&&n===3)x.expire_time=1800003600;
  if(mode==='nullStale'&&n>=2)x.updated_at=1800000000000-95000;
  if(mode==='nullSwap'&&n>=2)x.id+='_different';
  if(mode==='nullMissing')delete x.updated_at;
  if(mode==='priorTime'&&n>=2)x.updated_at=1800000000000+k*60000-2000;
  if(mode==='aliasChange'&&target&&k===2)m.user_id='other_'+x.user_id;
  if(mode==='shopChange'&&target&&k===2)m.shop_id='relabel_'+x.user_id;
  if(mode==='reprice'&&target&&k===2){x.price=(Number(x.price)-1).toFixed(2);
    x.fee=(Math.ceil(Number(x.price)*1.5)/100).toFixed(2);}
  if(mode==='differentTerms'&&target&&k===2)x.pay_method=2;
  if(mode==='otherId'&&target&&k===2)x.id+='_new';
  if(mode==='differentTotal'&&target&&k===2)x.num=4;
  if(mode==='otherBuyer'&&target&&k===2)m.user_id='nested_'+x.user_id;
  if(mode==='feeChange'&&target&&k===2)x.fee='0.00';
  if(mode==='typeChange'&&target&&k===2)x.real_num=String(x.real_num);
  if(mode==='absentTime'&&target&&k===2)delete x.updated_at;
  if((target||mode==='fullFreeze'||mode==='nullFreezeAll')&&
      ['flat','release','unbalanced','releasePlus','noTime','nullFreeze','nullFreezeAll',
       'fullFreeze','newId','lateFee','newOwner','newTerms','newTotal'].includes(mode)){
    x.num=5;
    x.frozen_num=k===1?(mode==='releasePlus'?2:1):0;
    x.real_num=k===2?(mode==='release'?0:mode==='unbalanced'?2:1):0;
    if(k===2){
      if(mode==='noTime')delete x.updated_at;
      if(mode==='newId')x.id+='_other';
      if(mode==='newOwner')m.user_id='new_'+x.user_id;
      if(mode==='newTotal')x.num++;
      if(mode==='newTerms')x.pay_method++;
      if(mode==='lateFee')x.fee='0.00';
    }
  }
};
