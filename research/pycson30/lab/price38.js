'use strict';
const el=i=>document.getElementById(i);
const nFields=[...document.querySelectorAll('input[type=number]')];
function fmt(x){return (x>0?'+':'')+x.toFixed(3)}
function setMetric(i,x,sign){
 let v=el(i);v.textContent=x;v.className=sign===undefined?'':sign>=0?'pos':'neg';
}
function look(){
 let a=cases[+el('plan').value],v={};
 for(let f of nFields){
  let x=f.valueAsNumber;
  if(!Number.isFinite(x)||x<+f.min||x>+f.max){
   el('alert').textContent='请检查参数，费用率和跌幅应在 0 到 99 之间。';el('results').hidden=true;return;
  }v[f.id]=x;
 }
 el('results').hidden=false;
 const net=(1-v.fee/100)*(1-v.slip/100)*(1-v.drop/100);
 const carry=1+v.apr/100*v.days/365;
 function ev(g,z){
   let paid=(a.locked+z)*(1+v.up/100),K=Math.max(v.minin,paid);
   return ((g*net+K-paid)*(1-v.wd/100)-v.wire)*(1-v.fx/100)-((1+v.fund/100)*K+v.flat)*carry-v.other;
 }
 function cap(goal){
   if(ev(a.gross,0)<goal)return -1;
   let lo=0,hi=1;
   while(ev(a.gross,hi/1000)>=goal&&hi<1e12)hi*=2;
   while(lo+1<hi){let m=Math.floor((lo+hi)/2);if(ev(a.gross,m/1000)>=goal)lo=m;else hi=m}
   return lo/1000;
 }
 let target=cap(v.goal),z=ev(a.gross,v.ask),win=0,exit=0,paid=(a.locked+v.ask)*(1+v.up/100);
 for(let o of a.out){
   if(ev(o.price,v.ask)>0)win+=o.p;
   if(o.price*net+Math.max(0,v.minin-paid)>=v.minout)exit+=o.p;
 }
 setMetric('need',target<0?'不可达':'$'+target.toFixed(3));
 setMetric('gap',target<0?'—':'$'+Math.max(0,v.ask-target).toFixed(3));
 setMetric('surplus',fmt(z),z);
 setMetric('chance',(win*100).toFixed(1)+'%');
 el('alert').textContent=(target<=0?'本条件下第十件没有正的买入预算。':z+1e-9<v.goal?'仍未达到净期望目标。':'当前输入达到算术目标，仍需要有效买单与交付复核。')+' 按填写价格，单笔达到最低提现额的模型概率为 '+(100*exit).toFixed(1)+'%。';
}
function choose(){
 let i=+el('plan').value;
 el('ask').value=cases[i].ask.toFixed(3);
 document.querySelectorAll('.basket').forEach((x,j)=>x.hidden=j!==i);look()
}
el('plan').onchange=choose;
for(let f of nFields)f.oninput=look;
el('reset').onclick=()=>{for(let f of nFields)f.value=f.defaultValue;choose()};
choose();
