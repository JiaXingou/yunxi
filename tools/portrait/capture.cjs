/** Capture the unanimated in-game meshes for visibility baking. Chrome is
 * isolated from network and user profiles. No tooling ships in the game. */
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '../..');
const out = path.resolve(process.argv[2]);
const include = new Set(process.argv.slice(3));
const variants = [];
for (const role of ['studio','porter','monk','drape']) for(const sex of ['m','f']) {
  for(const outfit of ['ivory', sex==='m'?'red':'jade', 'ink']) {
    if(role==='drape' && (sex!=='f'||outfit!=='ivory'))continue;
    const id = [sex,outfit,role].join('-');
    if (!include.size || include.has(id)) variants.push({role,sex,outfit,id});
  }
}
if(!variants.length || variants.length < include.size) throw Error('Unknown look');
fs.mkdirSync(out,{recursive:true});

async function capture() {
  const browser = await chromium.launch({executablePath:process.env.CHROME_BIN || undefined,
    args:['--disable-background-networking','--disable-extensions','--enable-unsafe-swiftshader']});
  try {
    const context = await browser.newContext({offline:true});
    const page = await context.newPage();
    const errors=[];
    page.on('pageerror',e=>errors.push(String(e)));
    await page.goto(pathToFileURL(path.join(root,'云息.html')).href);
    await page.waitForSelector('#stage[data-ready=yes]',{state:'attached'});
    // One chunk at a time keeps peak process memory independent of the number
    // of poses. Write to our own descriptor, never to a page-supplied path.
    let fd;
    await page.exposeFunction('writeMeshBlock', bytes=>{fs.writeFileSync(fd,Buffer.from(bytes,'base64'));});
    for(const look of variants) {
      const bin = path.join(out,look.id);
      fd=fs.openSync(bin+'.mesh','w');
      try {
        const meshes=await page.evaluate(async ({role,sex,outfit})=>{
          const person=window.makeHero(window.THREE,role==='monk'?'sit':'stand',outfit,{
            sex,outfit,studio:role==='studio'||role==='drape',porter:role==='porter',drape:role==='drape'
          });
          const list=[];
          async function dump(array) {
            const view = new Uint8Array(array.buffer,array.byteOffset,array.byteLength);
            let s='';
            for(let i=0;i<view.length;i+=16384)s+=String.fromCharCode(...view.subarray(i,i+16384));
            await window.writeMeshBlock(btoa(s));
          }
          const parts = person.children.filter(o=>o.isMesh);
          await dump(new Uint32Array([parts.length]));
          for (const o of parts) {
            const name = o.material.name, {position:p,normal:n} = o.geometry.attributes;
            const index = o.geometry.index.array;
            const type = o.material.transparent?0:name==='Jinyi.Hua.Skin'?2:
                name.startsWith('Jinyi.Hua.')?3:name==='Jinyi.hair'?4:1;
            list.push({name, vertices:p.count, triangles:index.length/3,type});
            await dump(new Uint32Array([p.count,index.length/3,type]));
            await dump(p.array);
            await dump(n.array);
            await dump(new Uint32Array(index));
          }
          for(const obj of parts){obj.geometry.dispose();obj.material.map?.dispose();obj.material.dispose();}
          return list;
        }, look);
        if(errors.length) throw Error(errors.join('\n'));
        console.log(look.id,meshes.map(o=>o.triangles).reduce((a,b)=>a+b),'triangles');
        fs.writeFileSync(bin+'.json',JSON.stringify(meshes,null,2));
      }finally{fs.closeSync(fd);fd=undefined;}
    }
  }finally{await browser.close();}
}
capture().catch(e=>{console.error(e);process.exitCode=1;});
