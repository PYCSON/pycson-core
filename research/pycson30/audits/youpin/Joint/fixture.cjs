// Simulated rendered rows for exercise.py. No network or browser.
const vm=require('node:vm'),lines=require('node:readline').createInterface({input:process.stdin});
const local=vm.createContext({});
const cell=innerText=>({innerText,getBoundingClientRect:()=>({height:44})});
const group=(tag,list)=>({...cell(''),querySelectorAll:s=>s===tag?list:[]});
lines.on('line',line=>{
  const {op,code,arg,html,url,origin}=JSON.parse(line);
  let result=true;
  if(op==='script')vm.runInContext(code,local);
  else if(op==='evaluate'){local.input=arg;result=vm.runInContext('('+code+')(input)',local)}
  else{
    const ctx={performance:{timeOrigin:origin},location:new URL(url),getComputedStyle:()=>({visibility:'visible'}),URLSearchParams};
    if(arg.rows){
      const lines=arg.rows.map(r=>group('td',[cell(arg.title),cell(r.userName??'PRIVATE'),cell('x '+r.surplusQuantity),cell('¥'+r.purchasePrice),cell('供应')]));
      const head=group('th',['饰品','买家','数量','求购单价','操作'].map(cell));
      ctx.document={querySelectorAll:s=>s==='[role=tabpanel]'?[group('tr',[head,...lines])]:
        s==='[role=tab][aria-selected=true]'?[cell('当前求购')]:[]};
    }else{
      const rows=html.split('class="sale-order-row">').slice(1).map(x=>{
        const href=x.match(/href="([^"]+)"/)[1];
        return {...cell([...x.matchAll(/<div>([^<]*)<\/div>/g)].map(m=>m[1]).join('\n')),
          querySelectorAll:s=>s==='a[href*="/item?id="]'?[{href}]:[],
          querySelector:s=>s.startsWith('button[aria-label="Add to cart"]')?{}:null};
      });
      ctx.document={querySelector:s=>s==='h1'?cell(html.match(/<h1>(.+)<\/h1>/)[1]):null,
        querySelectorAll:s=>s==='.sale-rows-list .sale-order-row'?rows:[]};
    }
    result=vm.runInNewContext('('+code+')('+arg.i+')',ctx);
  }
  console.log(JSON.stringify(result));
});
