const test=require('node:test'),a=require('node:assert/strict'),u=require('../Panel/audit.js');
const vm=require('node:vm'),fs=require('node:fs');
const url='https://api.youpin898.com/api/market/purchaseOrder/list';
const rows=(i=0,n=5)=>Array.from({length:n},(_,j)=>({marketHashName:u.names[i],
 id:String(2000000000000000000n+100n*BigInt(i)+BigInt(j)),buyerId:String(357357350+j),
 conditions:{min_float:0.15,max_float:0.38},price:431.57,status:'active',remainingQuantity:1}));
const clock=t=>({start:t,end:t+100,date:t});
const page=(r,t=0)=>({...u.inspect({data:{list:r}}),clock:clock(t)});
const four=()=>[0,1,2,3].map(i=>page(rows(i),1000*i));
const yes=d=>d.common_by_path.buyerId.length===1;
test('formally admissible four, still unconfirmed',()=>{
 const x=u.combine(four());a(yes(x));a.equal(x.eligible_windows,0);a.equal(x.confirmed_buyers,0);a.equal(x.ev,null)
});
test('five each but contradictory joint wear',()=>{
 const p=four();
 for(const [i,l,h] of [[0,0.22,0.23],[3,0.24,0.25]]){
 const r=rows(i);r[4].conditions={min_float:l,max_float:h};p[i]=page(r,i*1000);
 a.equal(p[i].ranges.buyerId.length,1)
 }
 a(!yes(u.combine(p)))
});
test('same account with overlapping ranges counted once',()=>{
 const r=rows();r[4].buyerId=r[1].buyerId;r[4].conditions.max_float=.35;
 const z=page(r);a.equal(z.report.candidate_counts.buyerId.screened,4);a(!z.ranges.buyerId.length)
});
test('one user with two disjoint bands, multiple valid regions kept',()=>{
 const r=rows(0,6);r[5].buyerId=r[4].buyerId;r[4].conditions.max_float=.24;r[5].conditions.min_float=.34;
 a.equal(page(r).ranges.buyerId.length,2)
});
test('order conflict, order alias, userId and by are never buyer evidence',()=>{
 const r=rows();r[1].id=r[2].id;r[0].buyerId=r[4].id;r[4].userId='666';r[4].by='4';delete r[4].buyerId;
 const z=page(r).report;a.equal(z.duplicate_rows,2);a.equal(z.candidate_counts.buyerId.screened,1);a.equal(z.account_shapes.buyerId.order_echo,1)
});
test('large keys survive without loss',()=>{
 const z=u.parse('[2000000000000000001,2000000000000000002]');
 a.deepEqual(z,['2000000000000000001','2000000000000000002'])
});
test('raw shape distinguishes missing blank null malformed',()=>{
 const r=rows();delete r[0].buyerId;r[1].buyerId=' ';r[2].buyerId=null;r[3].buyerId=true;
 a.deepEqual(page(r).report.account_shapes.buyerId,{missing:1,blank:1,null:1,abnormal:1,code:1})
});
for(const [name,patch] of Object.entries({zero:{remainingQuantity:0},unverified:{remainingQuantity:undefined,quantity:8},
 frozen:{frozen:1},badTotal:{quantity:1,filledQuantity:1},excess:{remainingQuantity:1000},null:{conditions:null},empty:{conditions:{}},
 other:{conditions:{seed:2}},omitted:{conditions:undefined},unknown:{possibleFlag:0},status:{status:'paused'},
 unsafe:{buyerId:1e19},invalid:{price:'invalid'},conflict:{orderNo:'42'},guard:{conditions:{min_float:.15,max_float:.22}}})){
 test(name+' is not screened in',()=>{
  const r=rows();Object.assign(r[0],patch);a.equal(page(r).ranges.buyerId.length,0)
 })
}
test('Falak, mixed product and unbound response',()=>{
 a.throws(()=>page([{marketHashName:'Falak'}]));a.throws(()=>page(rows().concat(rows(1))));
 a.equal(page([{id:'11'}]).report.product,null)
});
test('repeating a product, changing field namespace, or splitting clocks never completes four',()=>{
 const p=four();a.equal(u.combine([...p.slice(0,3),p[0]]).status,'incomplete');
 p[3]=page(rows(3).map(({buyerId,...r})=>({...r,buyer_id:buyerId})),3000);
 a(Object.values(u.combine(p).common_by_path).every(l=>!l.length));
 p[3].clock.date+=3000;a.equal(u.combine(p).status,'clock_conflict');
 p[3].clock=clock(30000);a.equal(u.combine(p).status,'outside_30s');
 p[3].clock=null;a.equal(u.combine(p).status,'no_clock')
});
test('same order changes terms, identity, disappears, cannot be rescued',()=>{
 const r=rows(),old=page(r);r[0].price--;r[1].buyerId='555';r[2].id='987';r[3].remainingQuantity=0;
 const res=u.compare(old,page(r,3000));a.equal(res.changed_terms,2);a.equal(res.changed_codes.buyerId,1);
 a.equal(res.unchanged_candidates.buyerId,1);a.equal(u.compare(old,page(r,0)),null);u.forget(old);a.equal(u.compare(old,page(r,3000)),null)
});
test('only limited list paths',()=>{
 const ok=(url,method='GET')=>u.route({request:{method,url}});
 a(ok(url));a(ok(url+'?templateId=32','POST'));
 for(const x of [url+'?sig=abc',url.replace('market','user'),url.replace('market','unrecognized'),url+'/create',url.replace('.com','.com.bad')])a(!ok(x));
 a(!ok(url,'PUT'))
});
const base=1800000000000;
function event(t=1000){
 return {request:{url,method:'POST'},startedDateTime:new Date(base+t).toISOString(),time:100,
 response:{status:200,headers:[{name:'Date',value:new Date(base+t).toUTCString()}],content:{mimeType:'application/json'}}}
}
test('unknown time or cache no synchronization',()=>{
 const e=event();const stamp=()=>u.stamp(e,base+1150,base);
 a(stamp());e.response._fromDiskCache=true;a(!stamp());e.response._fromDiskCache=false;
 e.response.headers.push({name:'Age',value:'3'});a(!stamp());e.response.headers=[];a(!stamp())
});
const forbidden=/35735735|2000000000000000|431\.57|Gold Toof|youpin898|rawPrivate/;
function setup(){
 let now=base,saved;const channels=new Set();
 class BroadcastChannel{
 constructor(){channels.add(this)}
 postMessage(msg){a(!forbidden.test(JSON.stringify(msg)));for(const c of channels)if(c!==this)c.onmessage({data:structuredClone(msg)})}
 close(){channels.delete(this)}
 }
 return function(){
 const els={status:{},save:{disabled:true},stop:{}};
 let cb;
 const scope=vm.createContext({chrome:{devtools:{network:{onRequestFinished:{addListener(f){cb=f},removeListener(){cb=null}}}}},
 BroadcastChannel,document:{getElementById:id=>els[id],createElement:()=>({click(){}})},setTimeout:()=>7,clearTimeout(){},
 Date:class extends Date{static now(){return now}},Blob:class{constructor([s]){saved=s}},URL:{createObjectURL(){return 'blob:local'}}});
 for(const name of ['audit','panel'])vm.runInContext(fs.readFileSync(__dirname+'/../Panel/'+name+'.js','utf8'),scope);
 return {els,send(i,t,status=200,custom=rows(i)){
 const e=event(t);now=base+t+120;e.response.status=status;e.getContent=f=>{a.equal(status,200);f(JSON.stringify({data:{list:custom}}),'')};cb(e)
 },save(){els.save.onclick();a(!forbidden.test(saved));return JSON.parse(saved)}}
 }
}
test('four passive simulated tabs, first stays fixed, no raw IDs or prices sent to peers or export',()=>{
 const make=setup(),p=[make(),make(),make(),make()];
 p.forEach((q,i)=>q.send(i,1000+i*2000));
 p[0].send(0,1000);p[0].send(0,9000);
 p[0].els.stop.onclick();a(p.every(q=>q.els.stop.disabled));const v=p[0].save();
 a.equal(v.pages.length,4);a.equal(v.repeat[0].unchanged_candidates.buyerId,5);
 a.equal(v.diagnostic.span_ms,6100);a.equal(v.diagnostic.eligible_windows,0)
});
test('access challenge stops without reading body',()=>{
 const make=setup(),q=make(),p=make();p.send(0,1000,403);a(q.els.stop.disabled);a.equal(p.save().reason,'access_or_format')
});
test('unknown quantity and condition keep raw repeat evidence isolated',()=>{
 const r=rows().map(({remainingQuantity,...v})=>({...v,quantity:999,conditions:null}));
 const a1=page(r),b=page(r,2000),cmp=u.compare(a1,b);
 a.equal(cmp.raw_repeats.buyerId,5);a.deepEqual(cmp.unchanged_candidates,{});
 a.equal(a1.report.quantities.total_only,5);a.equal(a1.report.terms.null_unverified,5)
});
test('joint guard around the lowest possible Gold Toof float',()=>{
 a.equal(u.band(0,150000000,220379296),null);
 a(u.band(0,150000000,220379297));
 a.equal(u.band(3,260000000,380000000),null)
});
