/** Capture WebGL views for the explicit, offline no-WebGL gallery. */
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const game = path.resolve(__dirname,'../../云息.html');
const out = path.resolve(process.argv[2]);
fs.mkdirSync(out,{recursive:true});

const scenes = [
  [0,.5], [1,1], [2,0], [3,0],
  [3,0,null,0,true], [3,0,'storm',3.7,true], [3,0,'storm',4],
  [0,0], [0,.5,'lamp',6.2], [2,0,'gift',2.59]
];
const outfits = ['m-ivory','m-red','m-ink','f-ivory','f-jade','f-ink'];
const file = name => path.join(out,name+'.webp');

async function capture() {
  const { chromium } = require('playwright');
  const browser=await chromium.launch({executablePath:process.env.CHROME_BIN||undefined,
    args:['--disable-background-networking','--disable-extensions','--enable-unsafe-swiftshader']});
  try {
    const ctx=await browser.newContext({offline:true,viewport:{width:648,height:936}});
    const page=await ctx.newPage();
    const errors=[];
    page.on('pageerror',e=>errors.push(String(e)));
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
    await page.goto(pathToFileURL(game).href);
    await page.waitForSelector('#stage[data-render=webgl][data-ready=yes]',{state:'attached'});

    await page.evaluate(()=>{
      // Intercept the real studio render in this isolated page only. Capture
      // before the browser composites the controls and discards the buffer.
      const build=window.makeLens;
      window.makeLens=(...args)=>{
        const lens=build(...args),render=lens.render.bind(lens);
        lens.render=(...params)=>{
          render(...params);
          window.preview=()=>{render(...params);return args[1].domElement.toDataURL('image/webp',.924)}
        };
        return lens
      };
      document.getElementById('mirrorOpen').click();
      document.getElementById('mLight').click();
      document.getElementById('mHide').click();
    });
    for(const key of outfits){
      const image=await page.evaluate(async key=>{
        const [sex,outfit]=key.split('-');
        document.getElementById(sex+'Choose').click();
        document.querySelector('[data-outfit="'+outfit+'"]').click();
        document.getElementById('mFront').click();
        document.getElementById('mCloseup').click();
        await new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)));
        return window.preview();
      },key);
      save(key,image);
    }
    await page.evaluate(()=>{
      document.getElementById('mCancel').click();
      // Freeze the normal tick. Manual frames use exactly the live draw path.
      modal='capture';ui.quality='high';engine.change(0)
    });
    for(const portrait of [false,true]){
      await page.setViewportSize(portrait?{width:720,height:1280}:{width:1440,height:900});
      await page.evaluate(()=>engine.resize());
      for(const sex of ['m','f']){
        for(let i=0;i<(portrait?4:scenes.length);i++){
          if(sex==='f'&&i===1)continue;  // landscape camera, no visible actors
          const image=await page.evaluate(async ({sex,params})=>{
            const [where,day,effect,age,full]=params;
            S.appearance=looksNormalize({active:sex,m:{outfit:'ivory'},f:{outfit:'ivory'}});
            sceneIndex=where;engine.jump(where);
            const now=60,fx=Object.fromEntries(acts.map(k=>[k,-100000]));
            if(effect)fx[effect]=now-age;
            const state={t:2.94,dt:4.82,now,where,day,quiet:false,age:33,power:0,q:0,fx,
              levels:full?[0,1,2,3,4,5,6,7,8,9]:[],beats:0,memory:[],mode:0};
            while(engine.draw(state)===false)await new Promise(r=>requestAnimationFrame(r));
            return engine.renderer.domElement.toDataURL('image/webp',.864);
          },{sex,params:scenes[i]});
          save(sex+'-'+(i+(portrait?10:0)),image);
        }
      }
    }
    if(errors.length)throw Error(errors.join('\n'));
  }finally{await browser.close()}
}
function save(key,data){
  if(!data.startsWith('data:image/webp;base64,'))throw Error('Expected WebP');
  const bytes=Buffer.from(data.split(',')[1],'base64');
  if(bytes.length<5000)throw Error('Empty capture '+key);
  fs.writeFileSync(file(key),bytes);
  console.log(key,bytes.length)
}

function pack(){
  function url(k){
    const b=fs.readFileSync(file(k));
    if(b.toString('ascii',8,12)!=='WEBP')throw Error('Invalid still '+k);
    return 'data:image/webp;base64,'+b.toString('base64')
  }
  const stills=Object.fromEntries(outfits.map(k=>[k,url(k)]));
  const male=Array.from({length:14},(_,i)=>url('m-'+i));
  const female=male.map((_,i)=>i%10===1?null:url('f-'+i));
  let html=fs.readFileSync(game,'utf8');
  for(const [name,data] of [['const studioStills',stills],['window.YX_BACK',male],['window.YX_BACK_F',female]]){
    const re=new RegExp('^'+name.replace('.','\\.')+'=.*;$','m');
    if(!re.test(html))throw Error('Missing '+name);
    html=html.replace(re,()=>name+'='+JSON.stringify(data)+';')
  }
  fs.writeFileSync(game,html)
}
if(process.argv.includes('--pack'))pack();
else capture().catch(e=>{console.error(e);process.exitCode=1});
