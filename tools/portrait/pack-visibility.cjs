/** Rebuild the inlined material visibility stream after capture and baking. */
const fs=require('node:fs');
const path=require('node:path');
const dir=process.argv[2];
const allowPartial=process.argv.includes('--preview');
const store={};
for(const sex of ['m','f']) for(const outfit of ['ivory',sex==='m'?'red':'jade','ink']) {
  for (const role of ['studio','porter','monk','drape']) {
    if(role==='drape' && (sex!=='f'||outfit!=='ivory'))continue;
    const id=[sex,outfit,role].join('-');
    const file=path.join(dir,id);
    if(allowPartial && !fs.existsSync(file+'.ao'))continue;
    const parts=JSON.parse(fs.readFileSync(file+'.json','utf8')).filter(o=>o.type);
    const raw=fs.readFileSync(file+'.ao');
    const count=parts.reduce((sum,p)=>sum+p.vertices,0);
    if(raw.length!==count || new Set(parts.map(p=>p.name)).size!==parts.length) throw Error('Stale mesh data for '+id);
    const bytes=Buffer.alloc((raw.length+1)>>1);
    for(let i=0;i<count;i++)bytes[i>>1]|=Math.round(raw[i]/17)<<((i&1)*4);
    store[id]={n:parts.map(m=>[m.name,m.vertices]),a:bytes.toString('base64')};
  }
}
const game=path.resolve(__dirname,'../../云息.html');
const html=fs.readFileSync(game,'utf8');
const tag=/^<script>const ambientStore=.+?;$/m;
if (!tag.test(html) || !Object.keys(store).length)throw Error('Missing visibility data');
fs.writeFileSync(game,html.replace(tag,()=>'<script>const ambientStore='+JSON.stringify(store)+';'));
console.log('Visibility presets',Object.keys(store).length);
