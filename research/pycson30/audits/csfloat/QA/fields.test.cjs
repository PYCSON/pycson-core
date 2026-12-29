'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),api=require('../Panel/audit.js');
const title='StatTrak™ Glock-18 | Gold Toof (Field-Tested)';
const row=i=>({market_hash_name:title,id:'order'+i,price:123,qty:2,bought_item_count:1,hybrid_properties:null,buyer_id:'person'+i});
const read=rows=>api.inspect(rows,'888');
const many=(n=5)=>Array.from({length:n},(_,i)=>row(i));
const view=arr=>read(arr).stats;
test('5 orders, qty 10, no buyer evidence',()=>{
 const r=view(many().map(({buyer_id,...x})=>({...x,by:buyer_id,user_id:buyer_id,seller_id:buyer_id})));
 assert.equal(r.distinct_order_keys,5);assert.deepEqual(r.after_filters,{});assert.equal(r.confirmed_buyers,0)
});
test('5 orders 4 values, repeated twice, verified still zero',()=>{
 const a=many();a[4].buyer_id=a[2].buyer_id;
 const s=api.compare(read(a),read(structuredClone(a)));
 assert.deepEqual(s.repeat_candidate_counts,{buyer_id:4});assert.equal(s.verified_buyers,0)
});
test('missing blank null invalid unsafe and duplicate normalized',()=>{
 const values=[undefined,'  ',null,[],{},1e20,'anonymous','000123','123',0];
 const s=view(values.map((v,i)=>({...row(i),buyer_id:v})));
 assert.deepEqual(s.fields.buyer_id,{missing:1,blank:1,null:1,invalid:4,unsafe_number:1,present:2});
 assert.equal(s.buyer_candidates.buyer_id,1)
});
test('each buyer path separate; order echoes suppressed',()=>{
 const s=view(many().map((r,i)=>({...r,buyer_id:r.id,buyer:{id:'same',steam_id:'s'+i}})));
 assert.equal(s.identifier_echoes,5);assert.deepEqual(s.after_filters,{'buyer.id':1,'buyer.steam_id':5})
});
test('duplication or conflict cannot manufacture paired orders',()=>{
 assert.equal(view([row(1),row(1)]).pairable_orders,0);
 assert.equal(view([{...row(1),order_id:'other'}]).pairable_orders,0);
 assert.equal(view([{...row(1),id:1e20}]).pairable_orders,0)
});
for(const patch of [{qty:0},{qty:1},{qty:0.5},{qty:'3'},{bought_item_count:3},{bought_item_count:null},{bought_item_count:undefined},
 {hybrid_properties:{min_float:0.17}},{hybrid_properties:{}},{expression:'abc'},{active:false},{status:'pending'},
 {remaining_qty:1},{unparsed:true},{expires_at:'future'},{price:0},{buyer:{extra:1}}]){
 test('unresolved '+JSON.stringify(patch),()=>assert.deepEqual(view([{...row(2),...patch}]).after_filters,{}))
}
test('condition not provided; bought count not provided',()=>{
 const {hybrid_properties,bought_item_count,...r}=row(0);
 const s=view([r]);assert.equal(s.conditions.unreported,1);assert.equal(s.quantity.qty_only,1);
 assert.equal(s.pairable_orders,0);assert.equal(s.confirmed_remaining,null)
});
test('changed buyer and changed price detected separately',()=>{
 const a=many(),b=many();b[0].buyer_id='diff';b[1].price++;
 const z=api.compare(read(a),read(b));
 assert.equal(z.same_order_terms,4);assert.equal(z.changed.buyer_id,1);assert.equal(z.repeat_candidate_counts.buyer_id,3)
});
test('out of scope title and wrappers',()=>{
 for(const x of [[{market_hash_name:'Falak'}],{data:[],orders:[]},[null],{error:true,data:[]},many(201)])
   assert.throws(()=>read(x));
 assert.equal(read({orders:[{id:'i'}]}).stats.product,null)
});
const root='https://csfloat.com/api/v1/listings/111/buy-orders';
test('strict GET allowlist',()=>{
 const route=(url,method='GET')=>api.route({request:{url,method}});
 assert.equal(route(root+'?limit=10').id,'111');
 for(const s of ['?limit=201','?token=abc','/','\n','?limit=1&limit=2','#'])assert.equal(route(root+s),null);
 assert.equal(route(root,'POST'),null);assert.equal(route(root.replace('.com','.com.example')),null)
});
test('Date precision, cache, negative span, stale callbacks, incompatible skew',()=>{
 const t=1800000000000,o={time:100,startedDateTime:new Date(t).toISOString(),response:{headers:[{name:'Date',value:new Date(t).toUTCString()}]}};
 const f=x=>api.timing(x,t+150,t-1),a=f(o);assert.equal(a.start_ms,t);
 for(const x of [{time:-1},{time:201},{_fromCache:true},{response:{headers:[]}},{response:{headers:[...o.response.headers,{name:'Age',value:'5'}]}}])assert.equal(f({...o,...x}),null);
 assert.equal(api.timing(o,t+5000,t-1),null);assert.equal(api.clocksAgree(a,{...a,date_ms:t+3000}),false)
});
test('classifies wear, pattern and sticker fields without retaining values or unsupported names',()=>{
 const hp={max_float:0.213789,min_float:0.151,paint_seeds:[16],applied_stickers:[321],confidential_marker:true};
 const s=view([{...row(0),hybrid_properties:hp}]);
 assert.deepEqual(s.condition_keys,{min_float:1,max_float:1,paint_seeds:1,applied_stickers:1,other_rows:1});
 assert(!/213789|confidential_marker/.test(JSON.stringify(s)));assert.equal(s.pairable_orders,0)
});
test('amounts missing, zero, invalid, possibly spent or inconsistent counted separately',()=>{
 const s=view([{}, {qty:0}, {qty:'1'}, {qty:1,bought_item_count:1},{qty:1,bought_item_count:2}]);
 assert.deepEqual(s.quantity,{missing:1,zero:1,invalid:1,possibly_spent:1,inconsistent:1})
});
