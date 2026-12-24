/**
 * Sample the actual in-game face editor for Blender. The sparse displacements
 * correspond to the vertex order of the game's unmerged GLB primitives.
 * node controls.cjs <build directory>
 */
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const out = path.resolve(process.argv[2]);
const url = pathToFileURL(path.resolve(__dirname, '../../云息.html')).href;

async function sample() {
  fs.mkdirSync(out,{recursive:true});
  const browser=await chromium.launch({executablePath:process.env.CHROME_BIN||undefined,
    args:['--disable-background-networking','--disable-extensions','--enable-unsafe-swiftshader']});
  try {
    const page=await browser.newPage({offline:true});
    const errors=[];
    page.on('pageerror',e=>errors.push(String(e)));
    await page.goto(url);
    await page.waitForSelector('#stage[data-ready=yes]',{state:'attached'});
    for (const sex of ['m','f']) {
      const file=path.join(out,sex);
      const props=await page.evaluate(async sex=>{
        await portraitReady;
        const options={sex,studio:true,outfit:'ivory',face:looksNormalize()[sex].face};
        const actor=window.makeHero(THREE,'stand','ivory',options);
        function snapshot() {
          return actor.children.map(({geometry:g,name})=>({
            name,rest:g.attributes.position.array.slice(),blink:g.morphAttributes.position?.[0].array.slice()
          }));
        }
        window.edition={actor,options,snapshot,base:snapshot()};
        return lookNames;
      },sex);
      const rows=[];
      for (const drape of sex==='f'?[false,true]:[false]) {
        const binary=await page.evaluate(async drape=>{
          const options={...window.edition.options,drape};
          const actor=drape?makeHero(THREE,'stand','ivory',options):window.edition.actor;
          const blob=exportLook(actor,options);
          if (drape)releaseActor(actor);
          const reader=new FileReader();
          return new Promise((resolve,reject)=>{
            reader.onload=()=>resolve(reader.result.split(',')[1]);
            reader.onerror=reject;
            reader.readAsDataURL(blob);
          })
        },drape);
        fs.writeFileSync(file+(drape?'-drape':'')+'.glb',Buffer.from(binary,'base64'));
      }
      for(const key of Object.keys(props)){
        const blocks=await page.evaluate(key=>{
          const {actor,options,base,snapshot}=window.edition;
          const refit=v=>{actor.userData.refit({...options.face,[key]:v});return snapshot()};
          const plus=refit(1),minus=refit(-1);
          const blocks=[];
          // Large arrays cross the browser boundary once per control.
          function encode(name,count,kind,formula,rows) {
            if(!rows.length)return;
            const data=new Uint8Array(new Float32Array(rows).buffer);
            let s='';
            for(let i=0;i<data.length;i+=16384)s+=String.fromCharCode(...data.subarray(i,i+16384));
            blocks.push({name,count,kind,formula,rows:btoa(s)});
          }
          for(const [j,mesh] of base.entries())for(const kind of ['rest','blink']){
            const b=mesh[kind];
            if(!b)continue;
            const p=plus[j][kind],m=minus[j][kind],count=b.length/3;
            const groom=!mesh.name.startsWith('Jinyi.Hua.');
            const flat=[],pos=[],neg=[],lift=[];
            let residual=0;
            for(let i=0;i<b.length;i+=3){
              const up=[0,1,2].map(k=>p[i+k]-b[i+k]);
              const down=[0,1,2].map(k=>m[i+k]-b[i+k]);
              const sum=up.map((x,k)=>x+down[k]);
              const largest=vec=>Math.max(...vec.map(Math.abs));
              if(!Number.isFinite(largest(sum)))throw Error('Nonfinite control '+key);
              if(largest(up)>1e-7)pos.push(i/3,...up);
              if(largest(down)>1e-7)neg.push(i/3,...down);
              if(groom){
                // Temple clearance is a single coupled positive half-wave.
                if(key==='width' && largest(sum)>1e-7)lift.push(i/3,...sum.map(d=>d/.66));
                if(largest(down)>1e-7)flat.push(i/3,...down.map(d=>-d));
              }else{
                residual=Math.max(residual,largest(sum));
              }
            }
            if(groom){
              encode(mesh.name,count,kind,'linear',flat);
              encode(mesh.name,count,kind,'temple',lift);
            }else if(residual<5e-7)encode(mesh.name,count,kind,'linear',pos);
            else {
              encode(mesh.name,count,kind,'plus',pos);
              encode(mesh.name,count,kind,'minus',neg);
            }
          }
          return blocks;
        },key);
        for (const b of blocks) rows.push({key,...b});
      }
      await page.evaluate(()=>{releaseActor(window.edition.actor);delete window.edition});
      if(errors.length)throw Error(errors.join('\n'));
      fs.writeFileSync(file+'.controls.json',JSON.stringify({sex,props,rows}));
      console.log(sex, Object.keys(props).length, 'sliders,', rows.length, 'displacements');
    }
  }finally{await browser.close()}
}
sample().catch(e=>{console.error(e);process.exitCode=1});
