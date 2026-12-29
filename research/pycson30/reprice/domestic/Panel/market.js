'use strict';
// Local CNY pressure scenarios only. The caller chooses either the observed or
// the field-complete book. Never splice the two or loosen a locked basket.
const DomesticMarket=(()=>{
  const int=Number.isSafeInteger;
  const validId=x=>typeof x==='string'&&x.trim()!=='';
  const money=x=>int(x)&&x>0&&x<=999999999;
  const ceil=(x,y)=>Math.ceil(x/y);
  const clock=()=>typeof performance!=='undefined'?performance.now():Date.now();
  const SCALE=10n**30n, GUARD=SCALE/2000n, WIDTH=20n*SCALE;
  const OUT=[[0n,730496n],[0n,597321n],[10000n,690000n],[0n,500000n]];
  const CASH=730000000n, FX=66994n*CASH/10000n;
  function decimal(v){
    if(typeof v!=='string'&&typeof v!=='number')return null;
    const s=String(v);
    if(s.length>40)return null;
    const z=/^([01])(?:\.(\d{1,30}))?(?:e-(\d{1,2}))?$/.exec(s);
    if(!z)return null;
    const power=30-(z[2]||'').length-Number(z[3]||0);
    if(power<0)return null;
    const value=BigInt(z[1]+(z[2]||''))*10n**BigInt(power);
    return value<=SCALE?value:null;
  }
  // Mean normalized wear is sum(q)/WIDTH. Translate an output interval
  // [lo+guard,hi-guard) to an integer half-open interval of sum(q).
  function interval(j,r){
    if(!Array.isArray(r)||r.length!==2)return null;
    const a=decimal(r[0]),b=decimal(r[1]);
    if(a===null||b===null||a+GUARD>=b-GUARD)return null;
    const [origin,span]=OUT[j];
    function edge(value){
      const p=20n*(1000000n*value-origin*SCALE);
      return p<=0n?0n:(p+span-1n)/span;
    }
    return [edge(a+GUARD),edge(b-GUARD)];
  }
  const min=(a,b)=>a<b?a:b, max=(a,b)=>a>b?a:b;
  function cells(books){
    if(!Array.isArray(books)||books.length!==4||books.some(p=>!Array.isArray(p)))return [];
    let lo=0n,hi=WIDTH+1n;
    for(let j=0;j<4;j++){
      const [a,b]=interval(j,[0.15,0.38]);
      lo=max(lo,a);hi=min(hi,b);
    }
    const boundaries=new Set([lo,hi]);
    const pages=books.map((rows,j)=>{
      const valid=[];
      for(const r of rows){
        if(!r||!validId(r.group)||!money(r.fen))continue;
        const z=r.range===null?[lo,hi]:interval(j,r.range);
        if(!z)continue;
        const a=max(lo,z[0]),b=min(hi,z[1]);
        if(a>=b)continue;
        boundaries.add(a);boundaries.add(b);
        valid.push({a,b,group:r.group,fen:r.fen});
      }
      return valid;
    });
    const ends=[...boundaries].sort((x,y)=>x<y?-1:x>y?1:0);
    const out=[];
    let last='';
    for(let i=1;i<ends.length;i++){
      const l=ends[i-1],h=ends[i],ladder=[];
      for(const page of pages){
        const best=new Map();
        for(const r of page)if(r.a<=l&&l<r.b)
          best.set(r.group,Math.max(best.get(r.group)||0,r.fen));
        if(best.size<5)break;
        // Order by bid before charging separately rounded sale/withdrawal fees.
        const row=[...best.values()].sort((a,b)=>b-a).slice(2,5);
        ladder.push(row.map(p=>{
          const after=p-ceil(15*p,1000);
          return after-Math.max(2,ceil(after,10000))*100;
        }));
      }
      if(ladder.length!==4)continue;
      const key=ladder.flat().join(',');
      if(last===key && out[out.length-1].h===l)out[out.length-1].h=h;
      else out.push({l,h,ladder});
      last=key;
    }
    return out;
  }

  // Reject conflicting observations. Identical repeated rows count once.
  // One float32 bucket per input skin is a conservative same-item safeguard.
  function inputs(pool,fee){
    if(!Array.isArray(pool)||!int(fee)||fee<0||fee>10000)return [];
    const seen=new Map(),bad=new Set(),rows=[];
    for(const t of pool){
      if(!t||!validId(t.item)||!validId(t.order)||![0,1].includes(t.family)||
          !money(t.fen)||!['held','cut','new'].includes(t.role))continue;
      const w=decimal(t.wear);
      if(w===null||w<15n*SCALE/100n||t.family===1&&w>=38n*SCALE/100n)continue;
      const keys=['a'+t.item,'o'+t.order,'w'+t.family+':'+Math.fround(Number(t.wear))];
      const sign=JSON.stringify([t.item,t.order,t.goods,t.family,t.fen,String(w),t.role]);
      let known=false;
      for(const k of keys){
        if(!seen.has(k))seen.set(k,sign);
        else if(seen.get(k)!==sign)bad.add(k);
        else known=true;
      }
      if(!known)rows.push({keys,t,kind:t.family+(t.role==='held'?0:2),
        q:w*(t.family?5n:2n),face:t.fen,paid:t.fen+ceil(t.fen*fee,10000)});
    }
    return rows.filter(r=>!r.keys.some(k=>bad.has(k)));
  }

  // Currency comparisons remain exact even at a zero remaining fourth bid.
  function score(ladder,g,paid){
    const weights=[g,g,10-g,10-g];
    const sums=[0,1,2].map(k=>ladder.reduce((s,p,i)=>s+weights[i]*p[k],0));
    const controls=ladder.every(([a,b],j)=>b*100>=12*66994 &&
      100*weights[j]*a<=45*(sums[1]+weights[j]*(a-b)));
    // sums / 2000 yuan, paid / 100 yuan, carry = 3657/3650.
    const spend=BigInt(paid)*3657n;
    const net=sums.map(s=>BigInt(s)*365000n-spend*2000n);
    const stress=net.map(x=>x-spend*20n);
    const line=v=>controls && v[0]>=FX && v[1]>0n && v[2]>=0n;
    const yuan=v=>Number(v)/Number(CASH);
    return {third:stress[1],report:{net:net.map(yuan),stress:stress.map(yuan),controls,
      stage:controls&&net[1]>=-FX,line:line(net),stressLine:line(stress)}};
  }

  function rate(lots,books,feeBps=0){
    if(!Array.isArray(lots)||lots.length!==10)return null;
    const rows=inputs(lots,feeBps);
    if(rows.length!==10)return null;
    const g=rows.filter(r=>r.t.family===0).length;
    if(g===0||g===10||![8,9].includes(rows.filter(r=>r.kind<2).length))return null;
    const wear=rows.reduce((s,r)=>s+r.q,0n);
    const band=cells(books).find(b=>b.l<=wear&&wear<b.h);
    return band?score(band.ladder,g,rows.reduce((s,r)=>s+r.paid,0)).report:null;
  }

  // Dual cost bounds for price/wear trade-offs. Slope estimates affect
  // speed only. Each suffix separately minimizes paid*unit + slope*q.
  // The admissible credit is at most slope times the upper (lower when
  // negative) wear bound. No rounding or linear model enters selection.
  const unit=2n*SCALE;
  function slopes(rows){
    const out=new Set();
    for(const f of [0,1]){
      const group=rows.filter(v=>v.kind===f).sort((a,b)=>a.paid-b.paid);
      if(group.length<2)continue;
      const a=group[0],b=group.at(-1);
      if(a.q!==b.q){
        const m=BigInt(b.paid-a.paid)*unit/(a.q-b.q);
        if(m)out.add(m);
      }
    }
    return [...out];
  }
  function add(a,b){
    return {paid:a.paid+b.paid,face:a.face+b.face,lo:a.lo+b.lo,hi:a.hi+b.hi,dual:a.dual.map((v,k)=>v+b.dual[k])};
  }
  // Within a fixed count per family and role, every possible continuation
  // has cost >= paid, face >= face and wear inside [lo,hi] (bounds need
  // not be attained by the same rows). Independence only relaxes pruning.
  function deck(rows,lambda,zero){
    rows.sort((a,b)=>a.paid-b.paid || a.face-b.face);
    const tails=Array(rows.length+1);
    tails[rows.length]=[zero];
    for(let i=rows.length-1;i>=0;i--){
      const v=rows[i],prior=tails[i+1],next=[zero];
      const prices=lambda.map(m=>BigInt(v.paid)*unit+m*v.q);
      for(let k=1;k<=Math.min(10,rows.length-i);k++){
        const prev=prior[k-1],other=prior[k];
        next.push({paid:prev.paid+v.paid,face:prev.face+v.face,
          dual:prices.map((p,i)=>other?min(p+prev.dual[i],other.dual[i]):p+prev.dual[i]),
          lo:other?min(other.lo,prev.lo+v.q):prev.lo+v.q,
          hi:other?max(other.hi,prev.hi+v.q):prev.hi+v.q});
      }
      tails[i]=next;
    }
    return {rows,tails};
  }
  const cheaper=(a,b)=>!b||a.paid<b.paid||a.paid===b.paid&&a.face<b.face;
  function better(a,b){
    if(!b)return true;
    for(let j=0;j<a.length;j++)if(a[j]!==b[j])return a[j]>b[j];
    return false;
  }
  function search(pool,books,feeBps=0,ms=700){
    const end=clock()+ms;
    const aborted={complete:false,choice:null};
    if(!(ms>0&&Number.isFinite(ms)))return aborted;
    const rows=inputs(pool,feeBps),bands=cells(books);
    const lambda=slopes(rows);
    const zero={paid:0,face:0,lo:0n,hi:0n,dual:lambda.map(()=>0n)};
    const decks=[0,1,2,3].map(k=>deck(rows.filter(v=>v.kind===k),lambda,zero));
    let visits=0,choice=null,key=null;
    const timeout={};
    try{
      for(const band of bands)for(let g=1;g<=9;g++){
        let best=null;
        const plans=[];
        for(const fills of [1,2])for(let f=0;f<=fills;f++){
          const counts=[g-f,10-g-fills+f,f,fills-f];
          if(counts.some((n,i)=>n<0||n>decks[i].rows.length))continue;
          const groups=[2,3,0,1].filter(i=>counts[i]).map(i=>({...decks[i],n:counts[i]}));
          const tail=[zero];
          for(let i=groups.length-1;i>=0;i--)tail.unshift(add(tail[0],groups[i].tails[0][groups[i].n]));
          plans.push({groups,tail});
        }
        plans.sort((a,b)=>a.tail[0].paid-b.tail[0].paid);
        for(const {groups,tail} of plans){
          const picked=[];
          function walk(j,start,left,paid,face,q){
            if((visits++&255)===0 && clock()>=end)throw timeout;
            if(j===groups.length){
              if(band.l<=q&&q<band.h&&cheaper({paid,face},best))
                best={paid,face,lots:picked.slice()};
              return;
            }
            const d=groups[j],extra=tail[j+1];
            for(let i=start;i<=d.rows.length-left;i++){
              const rem=d.tails[i][left];
              if(!cheaper({paid:paid+rem.paid+extra.paid,face:face+rem.face+extra.face},best)||
                  q+rem.lo+extra.lo>=band.h||q+rem.hi+extra.hi<band.l)return;
              if(best){
                const tiePossible=feeBps>0&&face+rem.face+extra.face<best.face;
                const budget=BigInt(best.paid-paid-(tiePossible?0:1))*unit;
                for(let k=0;k<lambda.length;k++){
                  const m=lambda[k];
                  if(rem.dual[k]+extra.dual[k]+m*(q-(m>0n?band.h-1n:band.l))>budget)return;
                }
              }
              const row=d.rows[i];
              picked.push(row.t);
              if(left===1)walk(j+1,0,groups[j+1]?.n,paid+row.paid,face+row.face,q+row.q);
              else walk(j,i+1,left-1,paid+row.paid,face+row.face,q+row.q);
              picked.pop();
            }
          }
          walk(0,0,groups[0].n,0,0,0n);
        }
        if(!best)continue;
        const {third,report}=score(band.ladder,g,best.paid);
        const rank=[report.stressLine,report.line,report.stage,report.controls,third,-best.face];
        if(better(rank,key)){
          key=rank;
          choice={lots:best.lots,face:best.face,group:g,score:report};
        }
      }
    }catch(err){
      if(err===timeout)return aborted;
      throw err;
    }
    return clock()>=end?aborted:{complete:true,choice};
  }
  return {search,rate};
})();
if(typeof module!=='undefined')module.exports=DomesticMarket;
