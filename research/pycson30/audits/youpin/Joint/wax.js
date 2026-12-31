// Read only the public, rendered sale rows, not cards in the shop popover.
i=>{
  const title=['StatTrak™ AUG | Death by Puppy (Field-Tested)','StatTrak™ UMP-45 | Neo-Noir (Well-Worn)'][i];
  const names=['stattrak-aug-death-by-puppy-field-tested','stattrak-ump-45-neo-noir-well-worn'];
  const path='https://waxpeer.com/'+names[i]+'/item';
  if(location.href!==path||document.querySelector('h1')?.innerText.trim()!==title)return null;
  const rows=[];
  for(const r of document.querySelectorAll('.sale-rows-list .sale-order-row')){
    if(!r.getBoundingClientRect().height||getComputedStyle(r).visibility!=='visible')continue;
    const links=r.querySelectorAll('a[href*="/item?id="]');
    const a=links[0],text=r.innerText.trim().split(/\s+/);
    if(links.length!==1||!a.href.startsWith(path+'?id=')||!/^\d{1,25}$/.test(a.href.slice(path.length+4)))return null;
    const f=text.filter(x=>/^0\.\d{4}$/.test(x)),p=text.filter(x=>/^\$\d{1,6}\.\d\d$/.test(x));
    if(f.length!==1||p.length!==1||text[0]!==['FT','WW'][i])return null;
    const wear=Number(f[0].slice(2)),price=Number(p[0].slice(1).replace('.',''));
    if(wear<[1500,3800][i]||wear>=[3800,4500][i]||!price)return null;
    const ok=text.length===4&&text[3]==='1m'&&!!r.querySelector('button[aria-label="Add to cart"]:not(:disabled):not([aria-disabled=true])');
    rows.push([a.href.slice(path.length+4),wear,price,ok]);
  }
  return rows.length>=[2,6][i]&&rows.length<=200?{origin:Math.floor(performance.timeOrigin),rows}:null;
}
