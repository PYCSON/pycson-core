'use strict';
// Local, normalized snapshots only. No market client. Do not retain raw inputs.
const DomesticTrial=(()=>{
  const node=typeof module!=='undefined'&&module.exports;
  const audit=node?require('./audit.js'):BuffAudit;
  if(node)globalThis.BuffAudit=audit; // Receiver scripts share BuffAudit in the browser.
  const ask=node?require('./asks.js'):AskSource;
  const pair=node?require('./observe.js').pair:PairProof;
  const bid=node?require('./bids.js'):BidSource;
  const market=node?require('./market.js'):DomesticMarket;
  const T=1800000000000, products=[968295,968412,968366,773704];
  const int=Number.isSafeInteger;
  const code=(x,p)=>typeof x==='string'&&x[0]===p&&/^[a-z][1-9][0-9]{0,4}$/.test(x);
  const money=x=>int(x)&&x>0&&x<1e9;
  const flag=x=>x===1||x===0||x===null;
  const asPrice=x=>(x/100).toFixed(2);
  const check=(ok,k='input')=>{if(!ok)throw Error(k);};
  function keys(o,list){
    check(o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===list.length&&
       list.every(k=>Object.hasOwn(o,k)));
  }
  function rows(p,width){
    check(Array.isArray(p.rows)&&p.rows.length<=100&&p.rows.every(x=>Array.isArray(x)&&x.length===width));
  }
  // Compact surrogate numbers are scoped to this single invocation.
  function pseudonyms(){
    const ids=new Map();
    return (k,v)=>{
      const key=k+'|'+v;
      if(!ids.has(key))ids.set(key,(ids.size+1).toString(16).padStart(32,'0'));
      return ids.get(key);
    };
  }
  const listName=g=>'StatTrak™ '+({
    968295:'UMP-45 | Neo-Noir (Field-Tested)',968412:'UMP-45 | Neo-Noir (Well-Worn)',
    968366:'UMP-45 | Neo-Noir (Battle-Scarred)',773704:'AUG | Death by Puppy (Field-Tested)'
  })[g];
  const physical=(family,w)=>family+':'+Math.fround(Number(w));
  const equalWear=(a,b)=>a.replace(/0+$/,'')===b.replace(/0+$/,'');
  const shape=(x,y)=>x.item===y.item&&x.order===y.order&&x.goods===y.goods&&equalWear(x.wear,y.wear);
  function marker(asset,order,family,w){
    return ['i:'+asset,'o:'+order,'w:'+physical(family,w)];
  }
  async function supply(p,alias,seen) {
    keys(p,['g','t','name','rows']);rows(p,8);
    check(products.includes(p.g)&&p.name===listName(p.g),'title');
    const items=p.rows.map(([a,o,fen,w,state,cool,own,pay])=>{
      check(code(a,'a')&&code(o,'l')&&money(fen)&&typeof w==='string'&&
        /^(?:0\.\d{1,30}|1(?:\.0{1,30})?)$/.test(w)&&[state,cool,own,pay].every(flag));
      const asset=a.slice(1),order='list_'+o;
      // Remember rejected rows as well, so changing a listing cannot create a new item.
      for(const k of marker(alias('asset',asset),alias('sell-order',order),+(p.g===773704),w))
        seen.set(k,(seen.get(k)||0)+1);
      return {goods_id:p.g,appid:730,game:'csgo',price:asPrice(fen),id:order,
        asset_info:{assetid:asset,paintwear:w,has_tradable_cooldown:cool},
        state_text:state===1?'在售':state===0?'已售出':null,is_mine:own,
        ...(pay===null?{}:{supported_pay_channels:pay?['observed']:[],supported_pay_methods:pay?[1]:[]})};
    });
    const data={page_num:1,items,goods_infos:{[p.g]:{market_hash_name:p.name}}};
    return ask.parse(JSON.stringify({code:'OK',data}),p.g,p.t.map(x=>x+T),alias);
  }
  const uid=x=>x===null?null:'account_'+x;
  const date=v=>v===null?null:T+v;
  async function demand(p,j,alias){
    keys(p,['g','t','mode','template','rows']);rows(p,17);
    check(p.g===audit.sets[0][j]&&['button','key','price'].includes(p.mode)&&
        ['matches_archive','absent','unknown'].includes(p.template),'product');
    const user_infos={},dom={values:[],resource:true,orderKeys:[]};
    if(p.mode==='button'){dom.actions=[];dom.templateStatus=p.template;}
    const items=p.rows.map(([o,u,v,s,fen,n,real,frozen,shown,range,start,expiry,fee,pay,cool,active,button])=>{
      check(code(o,'b')&&[u,v].every(x=>x===null||code(x,'u'))&&(s===null||code(s,'s'))&&
        money(fen)&&[n,real,frozen,shown].every(x=>x===null||int(x)&&x>=0&&x<=1e6)&&
        (range===null||range==='unknown'||Array.isArray(range)&&range.length===2&&
          range.every(x=>Number.isFinite(x)&&0<=x&&x<=1)&&range[0]<range[1])&&
        [start,expiry].every(x=>x===null||int(x)&&Math.abs(x)<1e11)&&
        (fee===null||fee===0||money(fee))&&[pay,cool,active].every(flag)&&
        (p.mode==='button'?(button==='own'||code(button,'u')):button===null));
      const id='bid_'+o,who=uid(u);
      if(who){
        const info={user_id:uid(v),shop_id:s===null?null:'store_'+s};
        check(!user_infos[who]||JSON.stringify(user_infos[who])===JSON.stringify(info),'identity');
        user_infos[who]=info;
      }
      dom.values.push([fen,shown]);
      dom.orderKeys.push(p.mode==='price'?null:id);
      if(dom.actions)dom.actions.push({oid:id,buyer:uid(button),own:button==='own'});
      return {id,goods_id:p.g,appid:730,game:'csgo',user_id:who,price:asPrice(fen),
        num:n,real_num:real,frozen_num:frozen,specific:range===null?[]:range==='unknown'?null:
          [{type:'wear',values:range}],created_at:date(start),expire_time:date(expiry),
        state:active===1?'progressing':'inactive',state_text:active===1?'求购中':'',
        fee:fee===null?undefined:asPrice(fee),
        ...(pay===1?{pay_method:1,supported_pay_channels:['observed']}:{}),
        ...(cool===1?{allow_tradable_cooldown:0,tradable_cooldown:0}:{})};
    });
    const raw=JSON.stringify({code:'OK',data:{page_num:1,items,user_infos}});
    const stamp=p.t.map(x=>x+T);
    const page=await audit.parse(raw,p.g,stamp,alias);
    page.paired=await pair.bind(raw,alias,stamp);
    await pair.reconcile(page,dom,alias);
    return page;
  }
  function checkFrame(r,index,prev){
    keys(r,['phase','seq','session','asks','bids']);
    check(r.phase==='ABCD'[index]&&int(r.seq)&&r.seq>0&&r.seq<=1e7&&code(r.session,'t'),'sequence');
    check(Array.isArray(r.asks)&&r.asks.length>=2&&r.asks.length<=4&&Array.isArray(r.bids)&&
      r.bids.length===(index?4:0),'missing_pages');
    const ids=r.asks.map(p=>p.g).sort().join(',');
    check(new Set(r.asks.map(p=>p.g)).size===r.asks.length&&r.asks.some(p=>p.g===773704)&&
      (!prev||prev.ids===ids),'scope');
    const pages=r.asks.concat(r.bids);
    let first=Infinity,end=-1,low=prev?.low??-Infinity,high=prev?.high??Infinity;
    for(const p of pages){
      check(Array.isArray(p.t)&&p.t.length===3&&p.t.every(x=>int(x)&&x>=0&&x<=86400000),'clock');
      const [a,b,d]=p.t;
      check(b>=a&&b-a<=15000&&d%1000===0&&d>=a-3000&&d<=b+2000,'clock');
      first=Math.min(first,a);end=Math.max(end,b);
      low=Math.max(low,d-b);high=Math.min(high,d+999-a);
    }
    const server=pages.map(p=>p.t[2]);
    check(low<=high&&end-first<=30000&&Math.max(...server)-Math.min(...server)<=30000,'clock');
    check(!index||Math.max(...r.asks.map(p=>p.t[1]))<=Math.min(...r.bids.map(p=>p.t[0])),'exit_before_supply');
    if(prev)check(prev.session===r.session&&r.seq===prev.seq+1&&first>prev.end&&
      end-prev.end<=85000,'not_adjacent');
    return {seq:r.seq,session:r.session,ids,end,low,high,spanMs:end-first};
  }
  async function frame(r,index,prev,alias){
    const clock=checkFrame(r,index,prev?.clock);
    const seen=new Map(),list=[];
    const summary={spanMs:clock.spanMs,asks:[],conflictingMaterials:0};
    for(const p of r.asks){
      const part=await supply(p,alias,seen);
      summary.asks.push(part.counts);
      list.push(...part.rows);
    }
    const lots=list.filter(x=>marker(x.item,x.order,x.family,x.wear).every(k=>seen.get(k)===1));
    summary.conflictingMaterials=list.length-lots.length;
    if(!index)return {clock,summary,seen,lots};
    const pages=[];
    for(const [j,p] of r.bids.entries())pages.push(await demand(p,j,alias));
    const {books,counts,rawBooks}=bid.prepare(pages,T+clock.end);
    summary.bids=counts;
    // A new time label, row order, fee or deadline does not refresh a frozen book.
    // Keep fingerprints private and compare all four pages against prior rounds.
    const signatures=r.bids.map(p=>JSON.stringify(p.rows.map(
      ([o,,,,fen,,,,shown,range])=>JSON.stringify([o,fen,shown,range])).sort()));
    return {clock,summary,lots,books,strict:books.map(p=>p.filter(o=>o.strict)),rawBooks,signatures};
  }
  function classify(a,b){
    const roles={held:0,cut:0,new:0,changed:0},pool=[];
    const prior=new Map(a.lots.map(x=>[x.item,x]));
    for(const x of b.lots){
      const y=prior.get(x.item);
      let role;
      if(y&&shape(x,y))role=x.fen<y.fen?'cut':'held';
      else if(!marker(x.item,x.order,x.family,x.wear).some(k=>a.seen.has(k)))role='new';
      else {roles.changed++;continue;}
      roles[role]++;pool.push({...x,role});
    }
    return {pool,roles};
  }
  function original(locked,current){
    const price={matched:0,missingOrChanged:0,priceRose:0,lowerPriceIgnored:0};
    const rows=new Map(current.map(x=>[x.item,x]));
    for(const x of locked){
      const y=rows.get(x.item);
      if(!y||!shape(x,y))price.missingOrChanged++;
      else if(y.fen>x.fen)price.priceRose++;
      else {price.matched++;if(y.fen<x.fen)price.lowerPriceIgnored++;}
    }
    return price;
  }
  function screen(result){
    return {complete:result.complete,score:result.choice?.score??null};
  }
  async function run(obj){
    keys(obj,['format','synthetic','feeBps','rounds']);
    check(obj.format==='pycson.cny.1'&&typeof obj.synthetic==='boolean'&&
      (obj.feeBps===null||int(obj.feeBps)&&obj.feeBps>=0&&obj.feeBps<=10000)&&
      Array.isArray(obj.rounds)&&obj.rounds.length>=2&&obj.rounds.length<=4);
    const alias=pseudonyms(),fee=obj.feeBps??0;
    const out={format:'pycson.cny.result.1',synthetic:obj.synthetic,feeBps:obj.feeBps,
      assumedFeeBps:fee,feeUnknown:obj.feeBps===null,conditionalOnly:true,realWindowsAdded:0,verifiedBuyers:0,
      confirmedFurnaces:0,executionVerified:false,receiptVerified:false,substitutions:0};
    const [A,B]=obj.rounds;
    const a=await frame(A,0,null,alias),b=await frame(B,1,a,alias);
    const {pool,roles}=classify(a,b);
    out.A=a.summary;out.B={...b.summary,roles};
    const strict=market.search(pool,b.strict,fee);
    out.B.strict=screen(strict);
    // A relaxed row is never an account. Never use this side calculation to pick a furnace.
    out.B.anonymousRowsOnly=screen(market.search(pool,b.rawBooks,fee));
    if(!strict.complete)return {...out,status:'strict_search_incomplete'};
    const basis=strict.choice?'strict':'conditional';
    const decision=strict.choice?strict:market.search(pool,b.books,fee);
    out.B.basis=basis;
    if(!decision.complete)return {...out,status:'search_incomplete'};
    if(!decision.choice)return {...out,status:'no_named_choice'};
    const {lots,group,face,score}=decision.choice;
    out.B.locked={gallery:group,cs20:10-group,faceFen:face,score};
    for(const k of ['held','cut','new'])out.B.locked[k]=lots.filter(x=>x.role===k).length;
    if(!score.stage)return {...out,status:'B_below_stage'};
    let prev=b;
    const history=[b.signatures];
    for(const i of [2,3]){
      const k='ABCD'[i];
      if(i>=obj.rounds.length)return {...out,status:k+'_missing'};
      let next;
      try{next=await frame(obj.rounds[i],i,prev,alias);}
      catch{return {...out,status:k+'_invalid'};}
      const price=original(lots,next.lots);
      const check=out[k]={...next.summary,price,score:null};
      if(price.matched!==10)return {...out,status:k+'_original_lost'};
      check.unchangedExitPages=next.signatures.filter((s,j)=>history.some(h=>h[j]===s)).length;
      if(check.unchangedExitPages===4)return {...out,status:k+'_unchanged_exit'};
      history.push(next.signatures);
      check.score=market.rate(lots,next[basis==='strict'?'strict':'books'],fee);
      if(!check.score)return {...out,status:k+'_depth_lost'};
      if(!check.score.stage)return {...out,status:k+'_below_stage'};
      prev=next;
    }
    out.chainStressLine=[score,out.C.score,out.D.score].every(s=>s.stressLine);
    return {...out,status:'pressure_rechecked'};
  }
  return {run};
})();
if(typeof module!=='undefined')module.exports=DomesticTrial;
