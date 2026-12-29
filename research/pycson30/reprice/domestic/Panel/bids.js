'use strict';
// Input is local, after BuffAudit.parse, PairProof.bind and PairProof.reconcile.
// Only counts may be exported. Keep orders whole until the actual wear is known.
const BidSource=(()=>{
  const goods=[968397,968438,773774,773764];
  const int=Number.isSafeInteger;
  const token=k=>typeof k==='string'&&/^[0-9a-f]{32}$/i.test(k);
  const money=p=>int(p)&&p>0&&p<=999999999;
  const qty=q=>Array.isArray(q)&&['integer','decimal'].includes(q[0])&&
                  int(q[1])&&q[1]>=0&&q[1]<=1000000;
  function wear(c){
    if(!Array.isArray(c)||c.length!==2)return;
    if(c[0]==='none'&&c[1]===null)return null;
    if(c[0]!=='wear'||!Array.isArray(c[1])||c[1].length!==2)return;
    const [a,b]=c[1];
    if(Number.isFinite(a)&&Number.isFinite(b)&&0<=a&&a<b&&b<=1)return [a,b];
  }
  function index(list,n,size) {
    if(!Array.isArray(list)||list.length!==n)return null;
    const map=new Map();
    for(const r of list){
      if(!Array.isArray(r)||r.length!==size||!token(r[0])||map.has(r[0]))return null;
      map.set(r[0],r);
    }
    return map;
  }
  function evidence(p) {
    const s=p.screen,rows=p.diagnostic.rows,n=rows.length;
    if(s?.kind==='price_only'&&!s.actions&&!s.cells)return {display:true};
    if(s?.kind!=='keyed')return {};
    const cells=index(s.cells,n,3);
    const actions=s.actions===undefined?undefined:index(s.actions,n,2);
    if(!cells||actions===null||new Set(rows.map(r=>r.oid)).size!==n)return {};
    let distinct=false;
    for(const [i,r] of rows.entries()){
      const m=p.paired[i],cell=cells.get(r.oid);
      if(!cell||cell[1]!==r.fen||cell[2]!==m.shown)return {};
      if(!actions)continue;
      const a=actions.get(r.oid);
      if(!a||a[1]!==null&&(!token(a[1])||a[1]!==m.profile))return {};
      if(![r.num,r.real,r.frozen].every(qty)||r.num[1]-r.real[1]-r.frozen[1]!==m.shown)return {};
      if(a[1]!==null&&m.shown>0&&new Set([r.num[1],r.real[1],m.shown]).size===3)distinct=true;
    }
    const supported=s.template==='matches_archive'||(s.template==='absent'&&distinct);
    return {display:true,actions,supported};
  }
  function add(map,k,v){
    if(!map.has(k))map.set(k,new Set());
    map.get(k).add(v);
  }
  function prepare(pages,stopMs){
    if(!Array.isArray(pages)||pages.length!==4)throw Error('bid_pages');
    const owners=new Map(),forward=new Map(),reverse=new Map(),stores=new Map();
    const bad=new Set(),excludedStores=new Set(),screens=[];
    let low=-Infinity,high=Infinity,end=0;
    for(let j=0;j<4;j++){
      const p=pages[j],rows=p?.diagnostic?.rows;
      if(p?.goods!==goods[j]||!Array.isArray(rows)||rows.length>100||!Array.isArray(p.paired)||
         p.paired.length!==rows.length||!Array.isArray(p.stamp)||p.stamp.length!==3||
         !p.stamp.every(int)||p.stamp[0]>p.stamp[1])throw Error('bid_page');
      const [a,b,d]=p.stamp;
      low=Math.max(low,d-b);high=Math.min(high,d+999-a);end=Math.max(end,b);
      const screen=evidence(p);
      screens.push(screen);
      for(const [i,r] of rows.entries()){
        const u=r.user,m=p.paired[i],v=m.profile;
        if(token(r.oid))owners.set(r.oid,(owners.get(r.oid)||0)+1);
        if(!token(u))continue;
        if(token(v)){add(forward,u,v);add(reverse,v,u);}
        if(token(m.shop))add(stores,u,m.shop);
        if(m.cancel_action||screen.actions?.get(r.oid)?.[1]===null)bad.add(u);
      }
    }
    const stop=stopMs??end;
    if(!int(stop)||stop<end)throw Error('bid_stop');
    // Collapse shops after checking all account links, even in rejected rows.
    // Distinct outer keys sharing one nested profile are ambiguous, not extra seats.
    for(const [u,vs] of forward){
      if(vs.size!==1||stores.get(u)?.size>1)bad.add(u);
      for(const v of vs){
        if(reverse.get(v).size>1)bad.add(u);
        if(u!==v&&forward.has(v)){bad.add(u);bad.add(v);}
      }
    }
    for(const u of bad)for(const shop of stores.get(u)||[])excludedStores.add(shop);
    const counts=[],books=[],rawBooks=[];
    for(const [j,p] of pages.entries()){
      const book=[],raw=[],screen=screens[j];
      const [a,b,d]=p.stamp,required=30000+stop-b+Math.max(0,high);
      const c={rows:p.diagnostic.rows.length,rawRows:0,uidMissing:0,uidNull:0,uidBlank:0,
        uidType:0,uidInvalid:0,uidValid:0,profileMismatch:0,nullExpiry:0,conditioned:0,
        ambiguousTerms:0,quantityGap:0,feeGap:0,paymentGap:0,cooldownGap:0,invalidPrice:0,
        ownRows:0,orderConflict:0,identityGap:0,timeGap:0,withoutSupply:0,zeroRealPositive:0,
        mappedRows:0,groups:0,strictRows:0,strictGroups:0};
      for(const [i,r] of p.diagnostic.rows.entries()){
        const m=p.paired[i],u=r.user,v=m.profile,oid=r.oid,fen=r.fen,range=wear(r.cond);
        const shape=['missing','null','blank','type','valid'].includes(r.uid_shape)?r.uid_shape:'invalid';
        c['uid'+shape[0].toUpperCase()+shape.slice(1)]++;
        if(r.link==='mismatch')c.profileMismatch++;
        if(range!==null)c.conditioned++;
        if(range===undefined)c.ambiguousTerms++;
        // Synthetic per-row keys for a relaxed economic upper bound only.
        // No profile, stock, ownership, deadline, or distinct buyer claim here.
        if(money(fen))raw.push({group:'row:'+j+':'+i,fen,range:range?.slice()??null});
        else c.invalidPrice++;
        const action=screen.actions?.get(oid);
        const own=action?.[1]===null||m.cancel_action===true;
        const supply=token(v)&&action?.[1]===v;
        if(own)c.ownRows++;
        if(!supply)c.withoutSupply++;
        const validOrder=token(oid)&&owners.get(oid)===1&&
             ['integer','text','prefixed'].includes(r.order_type);
        if(!validOrder)c.orderConflict++;
        const shop=stores.get(u)?.values().next().value;
        const linked=r.link==='linked'&&u===v;
        const mapped=shape==='valid'&&token(u)&&token(v)&&(linked||r.link==='mismatch')&&
              !bad.has(u)&&!excludedStores.has(shop);
        if(!mapped)c.identityGap++;
        const quantity=screen.display&&[r.num,r.real,r.frozen].every(qty)&&
              r.frozen[1]===0&&int(m.shown)&&m.shown>0&&r.num[1]-r.real[1]===m.shown;
        if(!quantity)c.quantityGap++;
        else if(r.real[1]===0)c.zeroRealPositive++;
        const open=r.expiry?.[0]==='null'&&r.expiry[1]==='unknown'&&r.expiry[2]==='unknown';
        if(open)c.nullExpiry++;
        const born=m.tm?.[0],ttl=m.tm?.[1];
        const dated=r.expiry?.[2]==='future'&&r.time_ok===true&&int(ttl)&&ttl<=60001&&ttl>required;
        const timed=low<=high&&r.created?.[2]==='past'&&int(born)&&born>=-45001&&born<=999&&
          d+born<=b+high&&!m.clock_block&&!['before_creation','after_date'].includes(m.ut?.[0])&&
          (dated||open&&ttl===null)&&m.dd!=='conflict'&&(!Array.isArray(m.dd)||m.dd[0]>required);
        if(!timed)c.timeGap++;
        if(m.fee!=='nominal')c.feeGap++;
        if(m.pay!==true)c.paymentGap++;
        if(m.cool!==true)c.cooldownGap++;
        if(!money(fen)||range===undefined||!validOrder||!mapped||own||!quantity||!timed||
            m.supply_block||r.active!==true)continue;
        const strict=!!(linked&&token(m.shop)&&supply&&screen.supported&&dated&&
            m.pay===true&&m.cool===true&&m.fee==='nominal');
        book.push({group:shop?'s:'+shop:'u:'+u,fen,range,strict});
      }
      c.rawRows=raw.length;
      c.mappedRows=book.length;
      c.groups=new Set(book.map(r=>r.group)).size;
      const strict=book.filter(r=>r.strict);
      c.strictRows=strict.length;
      c.strictGroups=new Set(strict.map(r=>r.group)).size;
      books.push(book);rawBooks.push(raw);counts.push(c);
    }
    return {books,rawBooks,counts};
  }
  return {prepare};
})();
if(typeof module!=='undefined')module.exports=BidSource;
