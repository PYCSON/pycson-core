'use strict';
// Generated materials, orders and buyer groups only. No marketplace reads.
// Independent control: enumerate physical combinations, use exact integer
// arithmetic and evaluate every order at the resulting output wear.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const M = require('../Panel/market.js');

const D = 730000000n; // common denominator in yuan
const FX = D * 66994n / 10000n;
const W = 20000000000n; // common denominator of mean normalized wear
const outputs = [[0n,730496n],[0n,597321n],[10000n,690000n],[0n,500000n]];
const up = (n,d) => (n+d-1n)/d;
const nanos = x => BigInt(Math.round(Number(x)*1e9));
const cash = n => Number(n)/Number(D);

function payout(price) {
  const p = BigInt(price);
  const after = p - up(15n*p,1000n);
  const withdraw = up(after,10000n);
  return after - 100n*(withdraw<2n ? 2n : withdraw);
}

function evaluate(lots,books,bps) {
  const held = lots.filter(x=>x.role==='held').length;
  const g = lots.filter(x=>x.family===0).length;
  if (held<8 || held>9 || !g || g===10) return null;
  const x = lots.reduce((v,t)=>v+nanos(t.wear)*(t.family===0 ? 2n : 5n),0n);
  const weights = [g,g,10-g,10-g].map(BigInt);
  const proceeds = [];
  for (const [j,[origin,span]] of outputs.entries()) {
    const y = (origin*W + span*x)*1000n;
    const inside = ([a,b]) => (nanos(a)+500000n)*W <= y && y < (nanos(b)-500000n)*W;
    if (!inside([0.15,0.38])) return null;
    const prices = new Map();
    for (const row of books[j]) {
      if (row.range && !inside(row.range)) continue;
      prices.set(row.group, Math.max(prices.get(row.group)||0,row.fen));
    }
    if (prices.size < 5) return null;
    // Remove the strongest group, then use the remaining second through fourth.
    proceeds.push([...prices.values()].sort((a,b)=>b-a).slice(2,5).map(payout));
  }
  const face = lots.reduce((total,t)=>total+t.fen,0);
  const paid = lots.reduce((total,t)=>total+BigInt(t.fen)+up(BigInt(t.fen)*BigInt(bps),10000n),0n);
  const gross = [0,1,2].map(k=>proceeds.reduce((s,v,j)=>s+weights[j]*v[k],0n));
  const controls = proceeds.every(([v,w],j)=>
    w*100n >= 12n*66994n && 100n*weights[j]*v <= 45n*(gross[1]+weights[j]*(v-w)));
  const net = gross.map(r=>r*365000n - paid*3657n*2000n);
  const stress = gross.map(r=>r*365000n - paid*3657n*2020n);
  const line = v => controls && v[0]>=FX && v[1]>0n && v[2]>=0n;
  const flags = {controls,stage:controls && net[1]>=-FX,line:line(net),stressLine:line(stress)};
  return {face,group:g,net:net.map(cash),stress:stress.map(cash),...flags,
    key:[flags.stressLine,flags.line,flags.stage,controls,stress[1],-face]};
}

function better(a,b) {
  for (let k=0;k<a.length;k++) if (a[k]!==b[k]) return a[k]>b[k];
  return false;
}

function exhaustive(pool,books,bps) {
  let best=null;
  const basket=[];
  function visit(i) {
    if (basket.length===10) {
      const v=evaluate(basket,books,bps);
      if (v && (!best || better(v.key,best.key))) best=v;
      return;
    }
    for (let n=i;n<=pool.length-(10-basket.length);n++) {
      basket.push(pool[n]);
      visit(n+1);
      basket.pop();
    }
  }
  visit(0);
  return best;
}

function check(pool,books,bps=0,context='fixture') {
  const expected=exhaustive(pool,books,bps);
  const snapshot=structuredClone(pool);
  const r=M.search(pool,books,bps);
  assert.equal(r.complete,true,context);
  if (!expected) {
    assert.equal(r.choice,null,context);
    return null;
  }
  const choice=r.choice;
  assert.ok(choice,context);
  const selected=choice.lots.map(t=>snapshot.find(s=>s.item===t.item && s.order===t.order));
  assert.equal(selected.length,10,context);
  assert.ok(selected.every(Boolean),context);
  assert.equal(new Set(selected.map(t=>t.item)).size,10,context);
  const actual=evaluate(selected,books,bps);
  assert.ok(actual,context);
  assert.deepEqual(actual.key,expected.key,context);
  assert.equal(choice.face,actual.face,context);
  assert.equal(choice.group,actual.group,context);
  for (const k of ['stage','line','stressLine','controls'])
    assert.equal(choice.score[k],actual[k],context+' '+k);
  for (const k of ['net','stress']) {
    assert.equal(choice.score[k].length,3);
    for (let j=0;j<3;j++)
      assert.ok(Math.abs(choice.score[k][j]-actual[k][j])<1e-8,
        context+' '+k+'['+j+'] expected '+actual[k][j]+' got '+choice.score[k][j]);
  }
  return choice.score;
}

function lot(i,family,raw,fen,role) {
  const wear=(raw/1e9).toFixed(9);
  const goods=family ? 773704 : raw<380000000 ? 968295 : raw<450000000 ? 968412 : 968366;
  return {item:'asset_'+i,order:'listing_'+i,goods,family,fen,wear,role};
}

function ten(fen=2500) {
  // Paired symmetrical perturbations avoid identical floats. Mean is exactly 0.4.
  return Array.from({length:10},(_,i)=>lot(i,i<5?0:1,
    (i<5?400000000:160000000)+(i%5-2)*100000,fen,i===9?'cut':'held'));
}

function bids(price=30000) {
  return Array.from({length:4},(_,j)=>Array.from({length:5},(_,i)=>
    ({group:'group_'+j+'_'+i,fen:price,range:null,strict:true})));
}

test('only eight or nine retained pieces with two collections can qualify',()=>{
  for (const n of [0,1,2,3]) {
    const pool=ten();
    pool.forEach((t,i)=>t.role=i<10-n?'held':i===9?'cut':'new');
    assert.equal(Boolean(check(pool,bids())),n===1||n===2);
  }
  assert.equal(check(ten().map((t,i)=>lot(i,0,400000000+i*20000,t.fen,t.role)),bids()),null);
});

test('guarded item and conditional wear intervals are lower-closed and upper-open',()=>{
  const pool=ten();
  const book=bids();
  // Commemoration = 0.2. After both guards 0.1995 accepts equality, 0.2005 rejects it.
  book[3][4].range=[0.1995,0.38];
  assert.ok(check(pool,book));
  book[3][4].range=[0.15,0.2005];
  assert.equal(check(pool,book),null);
  const edge=pool.map((t,i)=>i<5?lot(i,0,202000000+(i-2)*100000,t.fen,t.role):t);
  assert.ok(check(edge,bids())); // x=0.301
  edge[0].wear='0.201799999';
  assert.equal(check(edge,bids()),null);
});

test('one group counts once; unrelated conditions cannot lend a high price',()=>{
  const book=bids();
  book[0][4].group=book[0][0].group;
  assert.equal(check(ten(),book),null);
  book[0].push({group:'extra',fen:11000,range:null,strict:true},
               {group:'extra',fen:51000,range:[0.15,0.2],strict:true});
  const score=check(ten(),book);
  assert.ok(score.net[2]<score.net[1]-40);
});

test('minimum withdrawal, fee per material and both profit tests use actual settlement units',()=>{
  assert.ok(check(ten(2500),bids(30001),117).stressLine);
  const base=check(ten(1380),bids(15001));
  assert.ok(base.line && !base.stressLine);
  assert.equal(check(ten(1380),bids(15001),125).line,false);
  assert.ok(check(ten(1520),bids(15001)).stage);
  assert.equal(check(ten(1522),bids(15001)).stage,false);
});

test('account concentration and payout floor can each reject a positive net',()=>{
  const thin=bids(20000);
  thin[3].forEach(r=>r.fen=8210);
  const skewed=bids(18000);
  skewed[2].slice(0,3).forEach(r=>r.fen=55000);
  for (const b of [thin,skewed]) {
    const r=check(ten(900),b);
    assert.ok(r.stress[2]>0 && !r.controls && !r.stage && !r.line && !r.stressLine);
  }
});

test('seeded enumeration checks the best whole basket, flags, price ladder and stress',()=>{
  let seed=20261229;
  const draw=n=>{seed=(Math.imul(1664525,seed)+1013904223)>>>0;return Math.floor(seed*n/4294967296);};
  const stats={empty:0,line:0,missed:0};
  for (let c=0;c<72;c++) {
    const n=11+draw(4), retained=7+draw(n-7);
    const pool=Array.from({length:n},(_,i)=>{
      const family=i<2?i:draw(3)===0?1:0;
      const wear=family?151000000+draw(89000000):179000000+draw(472000000);
      return lot(i,family,wear,950+draw(3600),i<retained?'held':draw(2)?'cut':'new');
    });
    const books=bids().map((rows,j)=>{
      const mid=10500+draw(31500);
      return Array.from({length:8},(_,i)=>({
        group:'book_'+j+'_g'+(i<5?i:draw(7)),
        fen:mid+draw(5200),strict:true,
        range:draw(4)===0?[0.15,[0.22,0.29,0.33,0.375][draw(4)]]:null
      }));
    });
    const score=check(pool,books,0,'trial '+c);
    if (!score) stats.empty++;
    else if (score.stressLine) stats.line++;
    else stats.missed++;
  }
  assert.ok(Object.values(stats).every(n=>n>0),JSON.stringify(stats));
});

test('at exactly zero under stress the third bid fails and the fourth bid passes',()=>{
  // g=3, face 18250 fen; stress cost = 184.6785 yuan.
  // 3/20 of 18467 fen and 17/20 of 18468 fen give that exact return.
  const pool=Array.from({length:10},(_,i)=>lot(i,i<3?0:1,
    i<3?400000000+i*100000:160000000+i*100000,1825,i===9?'new':'held'));
  const book=bids(21000);
  for (const [j,rows] of book.entries()) rows[4].fen=j===0?18952:18953;
  const fourth=check(pool,book);
  assert.ok(fourth.stressLine && Math.abs(fourth.stress[2])<1e-8);
  for (const rows of book) rows[3].fen=rows[4].fen;
  const third=check(pool,book);
  assert.ok(!third.stressLine && Math.abs(third.stress[1])<1e-8);
});

test('duplicate listings never fill a slot, conflicting assets and float aliases are rejected',()=>{
  const pool=ten();
  const short=pool.slice(1);
  assert.equal(M.search([...short,{...short[0]}],bids()).choice,null);
  assert.ok(M.search([...pool,{...pool[0]}],bids()).choice);
  for (const edit of [{item:pool[1].item},{order:pool[1].order},
      {wear:(Number(pool[1].wear)+1e-10).toFixed(10)}]) {
    const bad=[{...pool[0],...edit},...pool.slice(1)];
    assert.equal(M.search(bad,bids()).choice,null);
    assert.equal(M.rate(bad,bids()),null);
  }
});

test('rate never substitutes and retains exact 30-place wear at a grade boundary',()=>{
  const pool=ten().map((t,i)=>i<5?lot(i,0,202000000+(i-2)*100000,t.fen,t.role):t);
  const chosen=M.search(pool,bids(),113).choice;
  assert.deepEqual(M.rate(chosen.lots,bids(),113),chosen.score);
  assert.equal(M.rate(chosen.lots.slice(1),bids(),113),null);
  const sparse=bids();
  sparse[1].pop();
  assert.equal(M.rate(chosen.lots,sparse,113),null);
  pool[0]={...pool[0],wear:'0.201799999999999999999999999999'};
  assert.equal(M.rate(pool,bids(),113),null);
  assert.equal(M.search(pool,bids(),113).choice,null);
});

test('two full held pages and two recent cuts can finish; exhausted budget returns no partial winner',()=>{
  const pool=Array.from({length:40},(_,i)=>lot(i,i<20?0:1,
    (i<20?390000000:160000000)+i*10000,2150+i,i%20===0?'cut':'held'));
  assert.deepEqual(M.search(pool,bids(),0,0),{complete:false,choice:null});
  const solved=M.search(pool,bids(),83);
  assert.equal(solved.complete,true);
  assert.ok(solved.choice.lots.every(r=>pool.includes(r)));
  assert.deepEqual(M.rate(solved.choice.lots,bids(),83),solved.choice.score);
});
