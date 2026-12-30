'use strict';
// Offline: synthetic response + rendered price/count pairs through the production parsers.
global.BuffAudit=require('../Panel/audit.js');
const proof=require('../Panel/observe.js');
const T=1800000000000,keys=new Map();
async function alias(kind,v){
  const k=kind+'|'+v;
  if(!keys.has(k))keys.set(k,(keys.size+1).toString(16).padStart(32,'0'));
  return keys.get(k);
}
const wire=process.argv[5]==='wire'?[]:null;
const plan=process.argv[4]?JSON.parse(process.argv[4]):null;
const mode=process.argv[2]||'exact';
const test=mode.startsWith('buyer_'),scenario=mode.slice(6);
const updates=mode.startsWith('delta_')?require('./update_cases.js'):null;
const eventMode=scenario.startsWith('life_event_later_event_')?scenario.slice('life_event_later_event_'.length):'';
const jointMode=scenario.startsWith('life_event_later_joint_')?scenario.slice('life_event_later_joint_'.length):'';
async function pass(n){
  let start=T+[0,0,60000,120000][n],s=start+(n===1?7100:500);
  if(scenario.startsWith('life_event_') && scenario!=='life_event_earlyRead')
    s=start+[6500,13100,3500,3500][n];
  // Offline timing experiment only. The production panel never waits here.
  if(updates&&scenario==='shifted'&&n>=2)s+=2000;
  if(plan)s=start+plan[n][0];
  const pages=[],rendered=[],profiles=proof.profiles();
  // Exercise the inspector function as a string, not handcrafted action evidence.
  const vm=require('node:vm');
  for(const [j,g] of BuffAudit.sets[0].entries()){
    const user_infos={},items=[];
    const trial=j===2&&n===2;
    const spare=updates?scenario!=='only5':test&&j===2&&scenario!=='thin';
    for(let i=0;i<(scenario.startsWith('life_event_later_span_')?7:spare?6:5);i++){
      const change=test&&j===2&&i===4;
      let u='maker_'+g+'_'+i,price=(j<2?246:287)-i;
      if(test){
        if(scenario==='typed')u=String(100000+j*100+i);
        if(change&&n===2&&scenario==='newC')u='fresh_account';
        price=i===5?98:(j<2?233:291)-i;
        if(change&&((n===2&&scenario==='cPrice')||(n===1&&scenario==='bPrice')))price=101;
      }
      user_infos[u]={user_id:u,shop_id:'synthshop_'+j+'_'+i};
      const x={goods_id:g,appid:730,game:'csgo',num:i===4?5:2,real_num:i===4?1:0,frozen_num:0,
        user_id:u,id:'#trade_'+g+'_'+i,price:price.toFixed(2),
        fee:(Math.ceil(price*15/10)/100).toFixed(2),
        state_text:'求购中',state:'active',specific:[],created_at:T/1000-100,
        expire_time:T/1000+3600,pay_method:1,supported_pay_channels:['regular'],
        allow_tradable_cooldown:0,tradable_cooldown:0};
      if(test){
        const m=user_infos[u];
        if(scenario!=='same')m.user_id=scenario==='typed'?Number(u):'p_'+u;
        if(scenario==='null')x.expire_time=null;
        if(change){
          if(scenario==='share')m.shop_id=user_infos[items[3].user_id].shop_id;
          if(scenario==='replace'&&n===1)x.id+='_replacement';
          if(scenario==='bQty'&&n===1)x.num+=1;
          if(scenario==='bExpiry'&&n===1)x.expire_time+=1;
          if(n===2){
            if(scenario==='sameBuyerNewOrder')x.id+='_new_order';
            if(scenario==='newC'){x.id+='_new';m.shop_id='new_shop';}
            if(scenario==='rotate')m.user_id='conflicting_profile';
            if(scenario==='many')m.user_id=user_infos[items[3].user_id].user_id;
            if(scenario==='cross')m.user_id=items[3].user_id;
            if(scenario==='missingshop')delete m.shop_id;
            if(scenario==='shopchange')m.shop_id='switched_shop';
            if(scenario==='fee')x.fee='0.00';
            if(scenario==='wear')x.specific=[{type:'wear',values:[0.15,0.16]}];
            if(scenario==='missingexpiry')x.expire_time=null;
            if(scenario==='frozen')x.frozen_num=1;
            if(scenario==='own')x.id+='_own';
          }
        }
        if(scenario==='thin'&&j===2&&n===2&&i===4)x.fee='0.00';
      }
      if(mode==='nullMismatch'){x.expire_time=null;user_infos[u].user_id='other_'+u;}
      if(trial&&i===4){
        if(mode==='duplicate'){x.user_id=items[0].user_id;x.id+='_replacement'}
        if(mode==='mismatch')user_infos[u].user_id='nested_other';
        if(mode==='expiry')x.expire_time=null;
        if(mode==='fee')x.fee='0.00';
        if(mode==='wear')x.specific=[{type:'wear',values:[0.15,0.16]}];
        if(mode==='frozen')x.frozen_num=1;
        if(mode==='empty')x.real_num=5;
        if(mode==='share')user_infos[u].shop_id=user_infos[items[0].user_id].shop_id;
      }
      if(['zeroTemplate','zeroAbsent','unknownTemplate'].includes(mode))x.real_num=0;
      if(eventMode)require('./event_cases.js')(eventMode,x,user_infos[u],j,i,n,T,start);
      else if(jointMode)require('./joint_cases.js').order(jointMode,x,user_infos[u],j,i,n,T);
      else if(updates)updates(scenario,x,user_infos[u],j,i,n,T,start,s);
      if(plan&&n<2&&scenario==='life_event_future')x.created_at=x.updated_at=T+2000;
      const preview=process.argv[6]||'';
      if(preview.startsWith('source8_ten')&&n===1){
        if(preview==='source8_ten_price'&&i<5){
          x.price=(140-i*2).toFixed(2);
          x.fee=(Number(x.price)*.015).toFixed(2);
        }
        if(j===0&&i===4){
          if(preview==='source8_ten_fee')x.fee='0.00';
          if(preview==='source8_ten_replaced'){
            x.id+='_new';x.user_id='new_buyer';
            user_infos[x.user_id]={user_id:x.user_id,shop_id:'new_shop'};
          }
        }
      }
      if((preview.startsWith('source8_pair')||preview==='bridge_swap')&&j===0&&i===4){
        if(preview==='source8_pair_thin')x.fee='0.00';
        if(n===1){
          if(preview==='bridge_swap'||preview==='source8_pair_buyer'||preview==='source8_pair_pool_buyer'){
            x.id+='_replacement';x.user_id='another_maker';
            user_infos[x.user_id]={user_id:x.user_id,shop_id:'another_shop'};
          }
          if(preview==='source8_pair_new')x.id+='_new';
          if(preview==='source8_pair_shop')user_infos[u].shop_id='changed';
          if(preview==='source8_pair_fee')x.fee='0.00';
          if(preview==='source8_pair_qty')x.num=2;
          if(preview==='source8_pair_price')x.price='250.00',x.fee='3.75';
        }
      }
      if(j===0&&i>=4){
        if(preview==='source8_shop'||preview==='source8_pair_pool_thin')user_infos[u].shop_id=user_infos[items[3].user_id].shop_id;
        if(preview==='source8_fee')x.fee='0.00';
        if(preview==='source8_qty')x.frozen_num=1;
        if(preview==='source8_wear')x.specific=[{type:'wear',values:[0.22,0.23]}];
      }
      if(preview.startsWith('cut_prefix_')){
        const k=preview.slice('cut_prefix_'.length);
        if(k.startsWith('qty')){
          const slot=Number(k.slice(3,4));
          if(j===slot){
            if(i>=4)x.real_num=x.num;
            if(['qty0spare','qty0lower','qty0wear','qty0swap','qty0tie'].includes(k)&&i===5)x.real_num=0;
            if(k==='qty0lower'&&i===5)x.user_id=items[4].user_id;
            if(k==='qty0wear'&&i===5)x.specific=[{type:'wear',values:[0.22,0.27]}];
            if(['qty0swap','qty0tie'].includes(k)&&i===5)x.price=items[4].price;
            if(['qty0fee','qty0shift'].includes(k)&&i===5)x.real_num=0;
          }
        }
        if(k==='repeat'&&j===0&&i>=4)x.user_id=items[0].user_id;
        if(k==='frozen'&&j===1&&i>=4)x.frozen_num=1;
        if(k==='wear'&&j===1)x.specific=[{type:'wear',values:[0.15,0.16]}];
        if(k==='cheap'&&j===0 || k==='weak'&&j<3 || ['rescue','twin'].includes(k)&&j<3 || k==='costly'&&j<2){
          const top={cheap:80,weak:125,rescue:184,twin:184,costly:130}[k];
          x.price=(top-i).toFixed(2);
        }
        if(k==='weak'&&j===3)x.price=(520-i).toFixed(2);
        if(k==='rescue'&&j===3)x.price=(490-i).toFixed(2);
        if(['last','twin'].includes(k)&&j===3)x.price=(80-i).toFixed(2);
        x.fee=(Math.ceil(Number(x.price)*1.5)/100).toFixed(2);
        if(k==='qty0fee'&&j===0&&i===5)x.fee='0.00';
        if(k==='qty0shift'&&j===1&&i===5)x.fee='0.00';
        if(k.startsWith('standing_'))require('./standing_cases.js')(k.slice(9),x,items,j,i,n,T);
        if(k==='shapes'&&j===0){
          if(i===1)delete x.user_id;
          if(i>1)x.user_id=[null,' ',125,'?'][i-2];
        }
        if((['absent','zero','feeGap','frozenBlank','expires'].includes(k)&&j===0 ||
            k==='fourth'&&j===3 || k==='outside'&&j===1)&&i>=4){
          if(i===4)x.user_id=null;else delete x.user_id;
          if(k==='zero')x.real_num=x.num;
          if(k==='feeGap')x.fee='0.00';
          if(k==='frozenBlank')x.frozen_num=1;
          if(k==='expires')x.expire_time=null;
        }
        if(['conflict','outside'].includes(k)&&j===0)x.specific=[{type:'wear',values:[0.22,0.27]}];
        if(k==='conflict'&&j===1)x.specific=[{type:'wear',values:[0.23,0.30]}];
      }
      if(preview.startsWith('gap8_')){
        const kind=preview.slice(5);
        if(kind.startsWith('slow')){
          const change=n===1&&kind==='slow'&&i===0;
          if(change)x.id+='_second';
          x.created_at=x.updated_at=(T+(change?11000:2000))/1000;
        }else if(kind==='chain'&&n===2){
          x.id='#trade_'+g+'_'+i+'_second';
          x.created_at=x.updated_at=T+9000;
        }else if(kind==='quantity'||kind==='tick'||kind==='untimed'){
          x.num=4;
          if(n===1&&kind!=='tick')x.real_num=1;
          if(n===1&&kind!=='untimed')x.updated_at=T+9000;
        }else if(n===1&&kind!=='flat'&&(kind!=='partial'||j!==2)&&(kind!=='spare'||i===5)){
          x.id+='_second';
          x.created_at=x.updated_at=kind==='old'?T+3000:kind==='edge'?T+8040:T+9000;
          if(kind==='seconds')x.created_at=x.updated_at=(T+9000)/1000;
          if(kind==='swap'&&j===0&&i===4){
            x.user_id='other_maker';
            user_infos[x.user_id]={user_id:x.user_id,shop_id:'other_shop'};
          }
        }
      }
      items.push(x);
    }
    if((test||updates)&&scenario==='reordered'&&n>=2)items.reverse();
    const raw=JSON.stringify({code:'OK',data:{page_num:1,items,user_infos}});
    profiles.add(raw);
    const p=await BuffAudit.parse(raw,g,[s,s+100,Math.floor(s/1000)*1000],alias);
    p.paired=await proof.pair.bind(raw,alias,p.stamp,mode.startsWith('delta_life_'),!!eventMode);
    const rows=[];
    function tr(labels,actions){
      return {offsetHeight:27,id:'',hasAttribute:()=>false,
        cells:labels.map((innerText,i)=>({innerText,contains:a=>i===6&&actions.includes(a)})),
        querySelectorAll:q=>q.includes('.btn-supply-sell')?actions:[]};
    }
    rows.push(tr(['','饰品','','买家','数量','求购单价','操作'],[]));
    for(const [i,x] of items.entries()){
      const bad=trial&&i===4,own=bad&&(mode==='own'||mode==='buyer_own');
      let left=x.num-x.real_num-x.frozen_num;
      if(process.argv[6]==='cut_prefix_qty0swap'&&j===0&&i>=4)left=i===4?1:0;
      if(bad&&mode==='total')left=x.num;
      const attributes={'data-goodsid':String(g),'data-orderid':x.id,'data-price':x.price,
        'data-buyerid':String(user_infos[x.user_id]?.user_id??''),'data-remain-num':String(left)};
      if(process.argv[6]==='cut_prefix_qty0buyer'&&j===0&&i===4)attributes['data-buyerid']='wrong_buyer';
      if(process.argv[6]==='cut_prefix_qty0stale'&&j===0&&i===4)attributes['data-remain-num']='1';
      if(own){delete attributes['data-buyerid'];delete attributes['data-goodsid']}
      if(bad&&mode==='wrongGoods')attributes['data-goodsid']='123';
      if(bad&&(mode==='wrongBuyer'||mode==='buyer_wrongBuyer'))attributes['data-buyerid']='other_account';
      if(bad&&mode==='wrongRemain')attributes['data-remain-num']='2';
      if(bad&&mode==='wrongPrice')attributes['data-price']='288.00';
      if(bad&&mode==='orderChange')attributes['data-orderid']+='_new';
      const button={offsetWidth:78,offsetHeight:32,click:()=>{throw Error('never click')},
        classList:{contains:x=>x===(own?'cancel-buy-order':'btn-supply-sell')},
        hasAttribute:k=>Object.hasOwn(attributes,k),getAttribute:k=>attributes[k]??null};
      const omit=process.argv[6]==='cut_prefix_qty0price'&&j===0||mode==='old'||(trial&&mode==='lost')||(mode==='noButtonsAfterB'&&n>0);
      rows.splice(1,0,tr(['','G','','n/a',String(left),'¥'+x.price,own?'终止求购':'供应'],omit?[]:[button]));
    }
    if(jointMode)require('./joint_cases.js').column(jointMode,rows,n,j,T);
    const location={origin:'https://buff.163.com',pathname:'/goods/'+g};
    const tmpl='<td><%= item.num - item.frozen_num - item.real_num %></td><a class="btn-supply-sell" data-orderid="<%=item.id%>" data-price="<%=item.price%>" data-buyerid="<%=user_infos[item.user_id].user_id%>" data-remain-num="<%=item.num-item.frozen_num-item.real_num%>">供应</a>';
    const textContent=process.argv[3]?require('node:fs').readFileSync(process.argv[3],'utf8'):
       updates||test||mode==='zeroTemplate'?tmpl:mode==='unknownTemplate'?tmpl.replace('item.num - item.frozen_num - item.real_num','item.num'):null;
    const document={querySelector:()=>null,querySelectorAll:k=>k.startsWith('script#')&&textContent?[{textContent}]:k==='table'?[{rows,offsetWidth:640,offsetHeight:460}]:[]};
    const performance={timeOrigin:s-200,now:()=>470,getEntriesByType:()=>[{
      name:location.origin+'/api/market/goods/buy_order?game=csgo&goods_id='+g,
      initiatorType:'xmlhttprequest',startTime:200,responseEnd:300,workerStart:0,transferSize:(trial&&mode==='cached'||j===0&&process.argv[6]==='cut_prefix_qty0cache')?0:4000}]};
    const expr='('+proof.rendered.toString()+')('+g+','+JSON.stringify([s-225,s,s+100])+')';
    const dom=JSON.parse(JSON.stringify(vm.runInNewContext(expr,{document,location,performance,URL})));
    if(wire)wire.push({raw,dom});
    rendered.push(await proof.pair.reconcile(p,dom,alias));
    pages.push(p);s+=plan?(plan[n][j+1]||0):1200;
  }
  return {record:{format:'pycson.buff.passive.1',reason:'complete',start,stop:plan?s+245:s-1050,pages,execution_verified:false},
    profiles:profiles.summary(),rendered};
}
(async()=>{const a=[];for(let i=0;i<4;i++)a.push(await pass(i));console.log(JSON.stringify(wire||a))})();
