'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {run}=require('../Panel/trial.js');
const demo=require('./demo.json');
const example=()=>structuredClone(demo);

test('synthetic four rounds lock 9+1, hold B prices despite C discount, remove identifiers',async()=>{
  const r=await run(example());
  assert.equal(r.status,'pressure_rechecked');
  assert.equal(r.chainStressLine,true);
  assert.equal(r.B.basis,'strict');
  assert.deepEqual(r.B.roles,{held:9,cut:1,new:0,changed:0});
  assert.equal(r.B.locked.faceFen,19500);
  assert.equal(r.B.locked.gallery,5);
  assert.equal(r.C.price.lowerPriceIgnored,1);
  assert.equal(r.D.price.matched,10);
  assert.ok(r.C.score.net[1]<r.B.locked.score.net[1]);
  assert.equal(r.substitutions,0);
  assert.equal(r.realWindowsAdded,0);
  assert.equal(r.confirmedFurnaces,0);
  assert.equal(r.conditionalOnly,true);
  assert.equal(r.executionVerified,false);
  assert.doesNotMatch(JSON.stringify(r),/"[alsubt]\d+"|account_|store_|list_|[a-f0-9]{32}/);
});

test('a new object plus a cut yields 8+2, no fills does not qualify',async()=>{
  const x=example();
  x.rounds[0].asks[0].rows.shift();
  const r=await run(x);
  assert.deepEqual(r.B.roles,{held:8,cut:1,new:1,changed:0});
  assert.equal(r.B.locked.new,1);
  const y=example();
  y.rounds[0].asks[1].rows[4][2]=1500;
  assert.equal((await run(y)).status,'no_named_choice');
});

test('known asset with new listing, same physical wear or recycled listing is never new',async()=>{
  for(const change of [[null,'l33'],['a33','l33'],['a33',null]]){
    const x=example(),row=x.rounds[0].asks[1].rows[4];
    if(change[0])row[0]=change[0];
    if(change[1])row[1]=change[1];
    row[4]=0;
    const r=await run(x);
    assert.equal(r.B.roles.changed,1);
    assert.equal(r.status,'no_named_choice');
  }
});

test('C and D cannot change B selection, rescue a disappeared lot, or absorb a rebound',async()=>{
  const x=example(),y=example(),z=example();
  x.rounds.splice(2);
  y.rounds[2].asks[0].rows[0][1]='l99';
  z.rounds[3].asks[1].rows[4][2]=1501;
  z.rounds[3].asks[1].rows.push(['a11','l11',1,'0.1609',1,0,0,1]);
  const r=await run(x),s=await run(y),t=await run(z);
  assert.deepEqual(r.B,s.B);
  assert.deepEqual(s.B,t.B);
  assert.equal(r.status,'C_missing');
  assert.equal(s.status,'C_original_lost');
  assert.equal(t.status,'D_original_lost');
  assert.equal(t.D.price.priceRose,1);
});

test('reordered frozen tables, stale timestamps, skipped frames and changed session stop C+D',async()=>{
  const x=example();
  x.rounds[3].bids.forEach((p,j)=>{p.rows=x.rounds[1].bids[j].rows.toReversed?.()||[...x.rounds[1].bids[j].rows].reverse();});
  assert.equal((await run(x)).status,'D_unchanged_exit');
  for(const mutate of [r=>r.seq++,r=>r.session='t2',r=>r.bids.pop(),
    r=>r.asks[0].t=[60050,60200,60000],r=>r.bids[3].t=[151050,151200,151000]]){
    const y=example();mutate(y.rounds[2]);
    assert.equal((await run(y)).status,'C_invalid');
  }
});

test('a conditional identity, missing expiry and unknown buy fee never become proof',async()=>{
  const x=example();x.synthetic=false;x.feeBps=null;
  for(const r of x.rounds.slice(1))for(const p of r.bids)for(const o of p.rows){
    o[2]=o[16]='u'+(1000+Number(o[1].slice(1)));o[11]=null;
  }
  const y=await run(x);
  assert.equal(y.B.basis,'conditional');
  assert.equal(y.B.strict.score,null);
  assert.equal(y.B.bids[0].profileMismatch,5);
  assert.equal(y.B.bids[0].nullExpiry,5);
  assert.equal(y.feeUnknown,true);
  assert.equal(y.verifiedBuyers,0);
  assert.equal(y.conditionalOnly,true);
  assert.equal(y.status,'pressure_rechecked');
});

test('anonymous rows and unknown quantity cannot qualify, strict B cannot downgrade C',async()=>{
  for(const edit of [o=>o[1]=null,o=>o[8]=null,o=>o[9]='unknown',o=>o[3]='s1']){
    const x=example();
    edit(x.rounds[1].bids[0].rows[1]);
    const r=await run(x);
    assert.equal(r.status,'no_named_choice');
    assert.ok(r.B.anonymousRowsOnly.score);
    assert.equal(r.B.locked,undefined);
  }
  const x=example();
  x.rounds[2].bids[0].rows[0][11]=null;
  assert.equal((await run(x)).status,'C_depth_lost');
});

test('wear restriction is checked against output, not inferred from a product tier',async()=>{
  const x=example();
  x.rounds[1].bids[0].rows[0][9]=[0.15,0.20];
  assert.equal((await run(x)).status,'no_named_choice');
  x.rounds[1].bids[0].rows[0][9]=[0.15,0.37];
  assert.equal((await run(x)).status,'pressure_rechecked');
});

test('strict whitelist rejects unrelated fields, raw identifiers, missing pages and invalid clocks',async()=>{
  for(const mutate of [r=>r.cookie='x',r=>r.asks[0].rows[0][0]='76561190000000000',
    r=>r.bids.pop(),r=>r.asks[0].name='wrong',r=>r.bids[0].t=[60000,60010,60000],
    r=>r.bids[2].t=[65500,65520,67000],r=>r.bids[0].rows[0].push('extra')]){
    const x=example();mutate(x.rounds[1]);
    await assert.rejects(()=>run(x));
  }
});
