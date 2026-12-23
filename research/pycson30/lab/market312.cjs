// Import locally saved Market.CSGO USD export pages. No account access.
// Output is an intermediate file with asset IDs. Do not commit or distribute.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {decodeHex}=require('@csfloat/cs2-inspect-serializer')
const [dir,idx,out]=process.argv.slice(2)
const read=p=>JSON.parse(fs.readFileSync(p)),I=read(idx),meta=read(dir+'.json')
assert(meta.success&&meta.currency==='USD')
const fields=['price','id','market_hash_name','classid','instanceid','real_instance','asset','old_price','stamp','base_id','float','phase','paintseed','paintindex','stickers','type','chance_to_transfer','source','inspect_certificate']
assert.deepEqual(meta.format,fields)
const stream=fs.createWriteStream(out+'.tmp'),cnt={rows:0,ok:0},floor={},bands=['Factory New','Minimal Wear','Field-Tested','Well-Worn','Battle-Scarred']
const skip=k=>cnt[k]=(cnt[k]||0)+1
async function main(){
 for(let j=0;j<meta.items.length;j++){
  const rows=read(path.join(dir,j+'.json'));assert(Array.isArray(rows)&&rows.length>0)
  for(const x of rows){
   cnt.rows++
   const [p,,n]=x,i=String(x[6]),rate=Number(x[16])
   if(!Number.isSafeInteger(p)||p<=0||p>=1e9||!Number.isSafeInteger(x[6])||x[6]<=0||x[17]!=='STEAM')continue
   const m=n.match(/^(StatTrak™ )?(.+) \(([^()]*)\)$/)
   if(!m||!I[m[2]])continue
   floor[n]=Math.min(floor[n]??Infinity,p)
   if(!(Number.isInteger(rate)&&rate>=0&&rate<=100)||!x[18]){skip('noInspect');continue}
   let v
   try{v=decodeHex(x[18])}catch{skip('parse');continue}
   if(String(v.itemid)!==i||!v.paintindex||v.souvenir||v.quality===12){skip('mismatch');continue}
   const [tier,l,h]=I[m[2]],w=v.paintwear
   if(!Number.isFinite(w)||w<l||w>h||bands[+(w>=.07)+(w>=.15)+(w>=.38)+(w>=.45)]!==m[3]){skip('range');continue}
   if(x[10]==null||!Number.isFinite(Number(x[10]))||Math.abs(Number(x[10])-w)>0.000001||
      (x[12]!=null&&Number(x[12])!==(v.paintseed??0))||(x[13]!=null&&Number(x[13])!==v.paintindex)){skip('conflict');continue}
   if(v.rarity!==({Con:1,Ind:2,Mil:3,Res:4,Cla:5})[tier]){skip('rarity');continue}
   const row=[i,n,p,w<1e-6?w.toFixed(28):w,v.paintseed??0,v.paintindex,v.defindex,rate].join('\t')
   if(!stream.write(row+'\n'))await new Promise(r=>stream.once('drain',r))
   cnt.ok++
  }
 }
 stream.end();fs.writeFileSync(out+'.stat',JSON.stringify({cnt,ts:meta.time,parts:meta.items.length,floor}));console.log(out,meta.time,cnt)
}
main().catch(e=>{console.error(e.message.slice(0,150));process.exit(1)})
