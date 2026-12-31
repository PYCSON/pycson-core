'use strict';
// This function is serialized as fixed source. Never interpolate response or user data.
function monumentTable(product=3,withLabels=false){
  const target=['109917','109937','50146','2137'][product];
  const title=['格洛克 18 型','M4A1消音版','AWP','法玛斯'][product]+'（StatTrak™） | '+
    ['大金牙','蒸汽波','野火','纪念碑'][product]+' (久经沙场)';
  if(location.origin!=='https://www.youpin898.com'||location.pathname!=='/market/goods-list')return null;
  const q=new URLSearchParams(location.search);
  if([...q].length!==3||q.get('templateId')!==target||q.get('gameId')!=='730'||q.get('listType')!=='20')return null;
  const visible=x=>x.getBoundingClientRect().height>0&&getComputedStyle(x).visibility==='visible';
  const select=(root,s)=>[...root.querySelectorAll(s)].filter(visible);
  const tabs=select(document,'[role=tab][aria-selected=true]');
  if(tabs.length!==1||tabs[0].innerText.trim()!=='当前求购')return null;
  const panes=select(document,'[role=tabpanel]');
  if(panes.length!==1)return null;
  const [head,...rows]=select(panes[0],'tr');
  if(!head||!rows.length||rows.length>200||
      select(head,'th').map(c=>c.innerText.trim()).join('|')!=='饰品|买家|数量|求购单价|操作')return null;
  const pairs=[];
  for(const row of rows){
    const c=select(row,'td');
    if(c.length!==5||c[0].innerText.trim()!==title||
       c[4].innerText.trim()!=='供应')return null;
    // The extension never reads the buyer column.
    const n=/^x\s*([1-9]\d{0,2})$/.exec(c[2].innerText.trim());
    const p=/^¥\s*(0|[1-9]\d{0,7})(?:\.(\d{1,2}))?$/.exec(c[3].innerText.trim());
    if(!n||!p)return null;
    pairs.push([Number(p[1]+(p[2]||'').padEnd(2,'0')),Number(n[1])]);
  }
  const view={origin:Math.floor(performance.timeOrigin),pairs};
  if(withLabels){
    // Desktop only. Read text only for actual collisions. No profile lookups.
    const keys=pairs.map(x=>x.join('/'));
    view.labels=keys.map((k,i)=>keys.indexOf(k)===keys.lastIndexOf(k)?null:
      select(rows[i],'td')[1].innerText.trim().slice(0,129));
  }
  return view;
}

const Display=(()=>{
  const models=['purchaseNum','quantity','difference','explicit','surplusQuantity'];
  const counts=rows=>{
    const m=new Map();
    for(const [p,n] of rows){
      const key=p+'/'+n;
      m.set(key,(m.get(key)||0)+1);
    }
    return m;
  };
  // Every row must be explained by the same model. Do not assign tied rows by rank.
  function match(raw,v,clock,at,after){
    if(!clock||!Number.isSafeInteger(v?.origin)||v.origin<=after||v.origin>clock.start||
       at<clock.end||at-clock.end>3000)return {status:'unbound'};
    const pairs=v.pairs;
    if(!Array.isArray(pairs)||pairs.length!==raw.length||!pairs.length||pairs.length>200||
       !pairs.every(x=>Array.isArray(x)&&x.length===2&&x.every(i=>Number.isSafeInteger(i)&&i>0)
         &&x[0]<1e10&&x[1]<=999))return {status:'row_mismatch'};
    const shown=counts(pairs),fits={};
    for(const k of models){
      const predicted=raw.map(r=>[r.fen,r[k]]);
      if(predicted.some(row=>row.some(x=>!Number.isSafeInteger(x)||x<=0)))continue;
      const test=counts(predicted);
      if(test.size===shown.size&&[...test].every(([key,n])=>shown.get(key)===n)){
        fits[k]=predicted.map(([p,n])=>shown.get(p+'/'+n)===1);
      }
    }
    const found=Object.keys(fits);
    return {status:found.length?'matched':'no_model',fits,origin:v.origin,at,
      totalAvailable:raw.every(r=>Number.isSafeInteger(r.purchaseNum)&&r.purchaseNum>0),
      unique:[...shown.values()].filter(n=>n===1).length,
      partial:raw.filter(r=>r.difference!==null&&r.difference<r.purchaseNum).length};
  }
  // A short local wait for rendering, never a refresh or a retry of a market request.
  const expressions=[0,1,2,3].map(i=>'('+monumentTable.toString()+')('+i+')');
  function observe(win,active,finish,product=3){
    const expression=expressions[product];
    let pending=true;
    const close=v=>{if(pending&&active()){pending=false;clearTimeout(limit);finish(v)}};
    const limit=setTimeout(()=>close(null),2400);
    function read(left){
      if(!pending||!active())return;
      try{
        win.eval(expression,(v,error)=>{
          if(!pending||!active())return;
          if(error)return close(null);
          if(!v&&left>0)return setTimeout(()=>read(left-1),250);
          close(v);
        });
      }catch{close(null)}
    }
    read(7);
  }
  return {match,observe};
})();
