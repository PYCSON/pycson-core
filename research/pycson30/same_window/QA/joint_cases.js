'use strict';
// Offline single-unit offers. Synthetic dedicated time column is a test contract,
// not a claim about the current layout of the live site.
const h='求购截止时间', control=['threshold','thresholdPlus','inside','startOld','lostDepth','renew','endOnly'];
function order(mode,x,m,j,i,n,t){
  x.num=1;x.real_num=0;x.state='progressing';
  x.created_at=x.updated_at=t+2000;
  x.price=(i===5?(mode==='inside'?156:135):(j<2?233:291)-i).toFixed(2);
  x.fee=(Math.ceil(Number(x.price)*1.5)/100).toFixed(2);
  if(mode==='lostDepth'&&i===5)x.fee='0.00';
  const target=j===2&&i===4;
  if(control.includes(mode)){
    if(target){
      if(n>=2)x.id+='_new_'+n,x.created_at=x.updated_at=t+(n-1)*60000+1000;
      if(n===2)x.expire_time=t+({threshold:98134,thresholdPlus:98135,inside:97500,
         startOld:96500,lostDepth:97500,renew:98250,endOnly:98080}[mode]);
    }
    return;
  }
  if(mode!=='confirmed'&&mode!=='conflict')x.expire_time=null;
  if(mode==='hiddenFee'&&target)x.fee='0.00';
  if(mode==='sameGroup'&&i===4)m.shop_id='synthshop_'+j+'_3';
  if(mode==='tie'&&j===2&&i===4)x.price='288.00',x.fee='4.32';
  if(mode==='replacement'&&target&&n===1)x.id+='_different';
}
function column(mode,rows,n,j,t){
  if(control.includes(mode)||mode==='none')return;
  const labels={payment:'付款截止时间',delivery:'发货截止时间',generic:'截止时间'};
  for(const [r,row] of rows.entries()){
    const target=j===2&&r===2; // descending original order index, reversed in DOM
    let text=new Date(t+3600000).toISOString().replace('.000','');
    if(target){
      if(mode==='firstOnly'&&n>0||mode==='secondOnly'&&n===0||mode==='tie'||mode==='badDate')text='2027-02-30 01:02:03Z';
      if(mode==='different'&&n===1||mode==='conflict')text=new Date(t+3500000).toISOString().replace('.000','');
      if(mode==='noZone')text=text.slice(0,-1);
      if(mode==='short'&&n===2)text=new Date(t+98000).toISOString().replace('.000','');
      if(mode==='injected')text='用户名 '+text;
    }
    if(mode==='offset')text=new Date(t+3600000+28800000).toISOString().replace('.000Z','+08:00');
    if(mode==='cn')text=new Date(t+3600000+28800000).toISOString().replace('.000Z',' 北京时间');
    row.cells.push({innerText:r?text:labels[mode]||h});
    if(mode==='duplicate')row.cells.push({innerText:r?text:h});
    for(const c of row.cells)Object.assign(c,{offsetWidth:42,offsetHeight:28,colSpan:1,rowSpan:1});
    if(target&&mode==='hidden')row.cells.at(-1).offsetWidth=0;
    if(target&&mode==='span')row.cells.at(-1).colSpan=2;
  }
}
module.exports={order,column};
