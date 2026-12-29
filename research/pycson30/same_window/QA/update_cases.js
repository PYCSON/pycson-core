// Generated observations only, four products.  n=0,1,2,3 denotes B1,B2,C,D.
module.exports=function(mode,x,m,j,i,n,T,start,s){
  x.price=(i===5?95:(j<2?233:291)-i).toFixed(2);
  x.fee=(Math.ceil(Number(x.price)*1.5)/100).toFixed(2);
  x.num=8;x.real_num=1;
  const spare=i===5,target=i===4,top=i<5;
  const old=T-95000;
  const recent=n===1?T+5400:start+200;
  x.updated_at=old;
  if(mode.startsWith('life_event_')){
    require('./activity_cases.js')(mode.slice(11),x,m,j,i,n,T,start);
    return;
  }
  if(mode.startsWith('life_')){
    require('./expiry_cases.js')(mode.slice(5),x,m,j,i,n,T);
    return;
  }
  if(mode.startsWith('flow_')){
    require('./flow_cases.js')(mode.slice(5),x,m,j,i,n,recent);
    return;
  }
  if(mode==='null'||mode==='aliasNull')x.expire_time=null;
  if(['alias','aliasNull'].includes(mode))m.user_id='nested_'+x.user_id;
  if(mode.startsWith('prior')){
    if(mode==='priorNull')x.expire_time=null;
    if(mode==='priorAlias')m.user_id='other_'+x.user_id;
    if(n<2||!top)return;
    if(mode==='priorSwap'){
      if(i===4){x.updated_at=String(T/1000+59);x.real_num=2;}
      if(i===3&&n===3){x.updated_at=String(T/1000+119);x.real_num=2;}
      return;
    }
    x.real_num+=n-1;
    x.updated_at=String(start/1000-(mode==='priorOut'?27:mode==='priorMixed'?j+1:1));
    if(mode==='priorNew')x.id+='_changed_'+n;
    if(mode==='priorNoTime')delete x.updated_at;
    return;
  }
  if(mode==='fieldTypes'){
    x.updated_at=[undefined,null,'',0,'bad',false][i];
    return;
  }
  if(mode==='oldClip'){x.created_at=T/1000-520;x.updated_at=T-490000;}
  if(mode==='only5'&&target&&n){x.updated_at=T+5400;x.real_num=2;}
  if(mode==='bothB'&&(target||spare)&&n){x.updated_at=T+5400;x.real_num=2;}
  if(mode==='timeOnly'&&n)x.updated_at=recent;
  if(mode==='broken'&&n===2){
    x.updated_at=[s+6000,T-150000,null,0,'1.00',''][i];
  }
  if(mode==='decoy'||mode==='reordered'){
    if(n&&spare){x.real_num+=n;x.updated_at=recent;}
    return;
  }
  if(mode==='split'){
    if(spare&&n)x.real_num+=n;
    if(target&&n)x.updated_at=recent;
    return;
  }
  if(n<2||!top||['only5','bothB','timeOnly','flat','broken'].includes(mode))return;
  if(mode==='early'||mode==='shifted'){
    // One event in C and one in D at +1100ms. Only expose events already seen.
    for(const cut of [T+60000,T+120000]){
      if(cut+1100>s)break;
      x.updated_at=String(cut/1000+1);
      x.real_num+=1;
    }
    return;
  }
  if(mode==='fifth'&&!target)return;
  if(mode==='alternate'){
    if(i===4){x.updated_at=T+60200;x.real_num=2;}
    if(i===3&&n===3){x.updated_at=T+120200;x.real_num=2;}
    return;
  }
  if(mode==='price'){
    const price=Number(x.price)-n;
    x.price=price.toFixed(2);
    x.fee=(Math.ceil(price*1.5)/100).toFixed(2);
    x.updated_at=recent;return;
  }
  x.updated_at=recent;
  x.real_num+=n-1;
  if(mode==='total'){x.num+=n-1;x.real_num=1;}
  if(mode==='terms')x.pay_method+=n;
  if(mode==='replace')x.id+='_new_'+n;
  if(mode==='quantityOnly')x.updated_at=old;
  if(mode==='oldMove')x.updated_at=start-24000;
  if(mode==='overlap')x.updated_at=start+99;
  if(mode==='seconds')x.updated_at=String(start/1000+(j===0?0:1));
  if(mode==='back'&&n===3)x.updated_at=T+30000;
  if(mode==='missing')delete x.updated_at;
  if(mode==='stringMS')x.updated_at=String(recent);
  if(mode==='revert'&&n===3){x.real_num=1;x.updated_at=old;}
  if(mode==='missedD'&&n===3){x.real_num=2;x.updated_at=T+60200;}
};
