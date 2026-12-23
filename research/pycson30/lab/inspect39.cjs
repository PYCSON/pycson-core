const fs=require('node:fs'), {parse}=require('csv-parse'),{decodeHex}=require('@csfloat/cs2-inspect-serializer')
const I=require('./index.json'),p=process.argv[2],bands=['Factory New','Minimal Wear','Field-Tested','Well-Worn','Battle-Scarred'],cnt={rows:0,ok:0},stream=fs.createWriteStream(p+'.tmp')
const skip=s=>cnt[s]=(cnt[s]||0)+1
async function run(){
 for await(const row of fs.createReadStream(p+'.csv').pipe(parse({columns:true}))){
 cnt.rows++
 const {item_id:i,name:n,price,inspect,delivery}=row
 if(!/^[1-9]\d{0,22}$/.test(i)||!/^\d+$/.test(price)||+price<=0||+price>=1e9||row.unlock_at||row.send_until||!['instant','regular'].includes(delivery))continue
 const m=n.match(/^(StatTrak™ )?(.+) \(([^()]*)\)$/)
 if(!m||!I[m[2]])continue
 const [tier,l,h]=I[m[2]],hex=inspect?.split('%20')[1]
 if(!hex){skip('noInspect');continue}
 let v
 try{v=decodeHex(hex)}catch{skip('parse');continue}
 if(String(v.itemid)!==i){skip('mismatch');continue}
 let w=v.paintwear??0
 if(!Number.isFinite(w)||w<l||w>h||bands[+(w>=.07)+(w>=.15)+(w>=.38)+(w>=.45)]!==m[3]||!v.paintindex){skip('range');continue}
 if(v.rarity!==({Con:1,Ind:2,Mil:3,Res:4,Cla:5})[tier]){skip('rarity');continue}
 if(w>0&&w<1e-6)w=w.toFixed(28)
 if(!stream.write([i,n,+price,w,v.paintseed??0,v.paintindex,v.defindex,delivery].join('\t')+'\n'))await new Promise(r=>stream.once('drain',r))
 cnt.ok++
 }
 stream.end();fs.writeFileSync(p+'_counts.json',JSON.stringify(cnt));console.log(p,cnt)
}
run().catch(()=>{console.error('Incomplete');process.exit(1)})
