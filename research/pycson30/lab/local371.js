'use strict';
const get=id=>document.getElementById(id), f=x=>x===null?'—':(x>=0?'+':'')+x.toFixed(3);
const fields=[...document.querySelectorAll('input[type=number]')];
let history37=null;
function terms(){
 let obj={};
 for(let a of fields){
  const x=a.valueAsNumber;
  if(!Number.isFinite(x)||x<0||x>Number(a.max))throw Error('请检查费用输入框的取值范围。');
  obj[a.id]=x;
 }
 let c=obj, rate=(1-c.sell/100)*(1-c.slip/100)*(1-c.extra/100)*(1-c.draw/100)*(1-c.fx/100);
 return (ask,gross)=>{
  let bill=ask*(1+c.up/100)*(1+c.infee/100)+c.flat;
  let debit=bill*(1+c.apr/100*c.days/365)+c.other+c.wire*(1-c.fx/100);
  return {ev:rate*gross-debit,paid:bill,need:debit/rate,cap:(rate*gross-debit)/rate/gross*100};
 };
}
function showTable(target,heads,rows){
 let table=document.createElement('table'),header=table.createTHead().insertRow(),body=table.createTBody();
 for(let label of heads){let td=document.createElement('th');td.textContent=label;header.append(td)}
 for(let data of rows){
  let r=body.insertRow();
  for(let x of data){
   let td=r.insertCell();td.textContent=x;
   if(typeof x==='string'&&/^[+-]\d+\./.test(x))td.className=x.startsWith('+')?'pos':'neg';
  }
 }
 get(target).replaceChildren(table);
}
function ensure(x){if(!x)throw Error('数据不符合 3.7 普通保密级原始报告格式。请选对应的累计 JSON。')}
const pos=n=>Number.isSafeInteger(n)&&n>0;
function parse37(d){
 ensure(d.format==='PYCSON37_WATCH'&&d.mode==='Cla_Normal'&&Array.isArray(d.samples)&&d.samples.length>0&&d.samples.length<=1000);
 let fixed,last=-Infinity;
 return d.samples.map(s=>{
  ensure(s.format==='PYCSON37'&&s.mode===d.mode&&s.frame?.d&&s.books&&Array.isArray(s.fixed?.cash));
  const t=Date.parse(s.end),ids=s.fixed.cash;
  ensure(Number.isFinite(t)&&t>last&&ids.length===10&&ids.every(i=>typeof i==='string'&&/^\d+$/.test(i))&&new Set(ids).size===10);
  last=t;if(!fixed)fixed=ids.join(',');ensure(fixed===ids.join(','));
  let left=anchor.slice(),ask=0;
  for(let id of ids){
   if(!Object.hasOwn(s.frame.d,id))continue;
   let [p,n,w]=s.frame.d[id];ensure(pos(p));
   let i=left.findIndex(r=>r[0]===n&&r[1]===Number(w));
   ensure(i>=0);left.splice(i,1);ask+=p/1000;
  }
  const counts=[0,0,0],gross=[0,0,0],used=new Set();
  for(let o of outcomes){
   let book=s.books[o.n];if(!book)continue;
   ensure(Array.isArray(book.orders)&&Array.isArray(book.unknown_quotes));
   let prices=[];
   for(let a of book.orders.concat(book.unknown_quotes)){
    ensure(pos(a.price)&&pos(a.remaining)&&pos(a.tag)&&!used.has(a.tag));used.add(a.tag);
    let b=a.filters;
    if(b!==null){
      ensure(typeof b==='object'&&!Array.isArray(b)&&Object.keys(b).every(k=>['float_min','float_max'].includes(k)));
      let l=Number(b.float_min??0),h=Number(b.float_max??1);
      ensure(l>=0&&l<h&&h<=1);
      if(Object.keys(b).length&&!(o.w>l+.000001000001&&o.w<h-.000001000001))continue;
    }
    prices.push(a.price);
   }
   prices.sort((a,b)=>b-a);
   for(let j=0;j<3&&j<prices.length;j++){counts[j]++;gross[j]+=prices[j]*o.p/1000}
  }
  return {time:new Date(t+8*3600000).toISOString().slice(5,19).replace('T',' '),key:!left.some(r=>r[0]===pivot[0]&&r[1]===pivot[1]),avail:10-left.length,ask,counts,gross};
 });
}
function update(){
 get('adjust').replaceChildren();get('localgrid').replaceChildren();
 try{
  const price=terms();
  showTable('adjust',['观察组','炉数','预付额','保本毛回款','批次净期望','剩余跌幅空间'],examples.map(x=>{
    let z=price(x.ask,x.gross);return [x.name,x.size,z.paid.toFixed(2),z.need.toFixed(2),f(z.ev),z.cap.toFixed(3)+'%'];
  }));
  if(!history37)return;
  let good=0,positive=0;
  let rows=history37.map(s=>{
    let v=s.gross.map((g,i)=>s.avail===10&&s.counts[i]===outcomes.length?price(s.ask,g).ev:null);
    if(v[1]!==null){good++;if(v[1]>0)positive++}
    return [s.time,s.key?'在售':'未见',s.avail+'/10',s.avail===10?s.ask.toFixed(3):'—',s.counts.join(' / '),...v.map(f)];
  });
  get('msg').textContent=history37.length+' 轮中，原十件齐全且有完整第二笔买单的有 '+good+' 轮，单炉净期望为正的有 '+positive+' 轮。同一批挂单最多支持一次使用。';
  showTable('localgrid',['结束时间','关键 Falak','在售','十件挂牌','覆盖数 1 / 2 / 3','按第 1 笔','按第 2 笔','按第 3 笔'],rows.reverse());
 }catch(e){get('adjust').textContent=e.message;if(history37)get('msg').textContent='费用参数有误，暂不估值。'}
}
let tick=0;
get('upload').onchange=async function(){
 const id=++tick,file=this.files[0];history37=null;update();get('msg').textContent='';
 if(!file)return;
 try{
  if(file.size>128*1024*1024)throw Error('文件超过 128 MB，请改用 3.7 桌面程序离线导入。');
  let text=await file.text();if(id!==tick)return;
  history37=parse37(JSON.parse(text.replace(/^\uFEFF/,'')));update();
 }catch(e){get('msg').textContent=file.size>128*1024*1024?e.message:'未能核对原配方。请使用 3.7 普通保密级累计 JSON，其他模式请用桌面版。'}
};
get('clear').onclick=()=>{tick++;history37=null;get('upload').value='';get('msg').textContent='已清除本页导入数据。';update()};
get('reset').onclick=()=>{fields.forEach(x=>x.value=x.defaultValue);update()};
fields.forEach(x=>x.oninput=update);update();
