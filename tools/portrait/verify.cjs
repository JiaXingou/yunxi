/**
 * Playwright acceptance checks for the actual offline file.
 * Runs in fresh isolated contexts. Does not touch a player's profile or saves.
 * CHROME_BIN=/path/to/chrome node tools/portrait/verify.cjs
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const game = pathToFileURL(path.resolve(__dirname, '../../云息.html')).href;
const launch = args => chromium.launch({executablePath:process.env.CHROME_BIN || undefined,
  args:['--disable-background-networking','--disable-extensions','--enable-unsafe-swiftshader',...args]});
const raf = page => page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true)))));
const stage = page => page.locator('#stage').evaluate(n=>({...n.dataset}));
const mirror = page => page.locator('#mirror').evaluate(n=>({...n.dataset}));
async function enter(page){
  await page.waitForFunction(()=>!initial&&!transitioning);
  await page.keyboard.press('p');
  await page.waitForSelector('#mirror[data-ready]');
}
async function click(page,selector){
  await page.locator(selector).click();
  await raf(page);
}
async function inGame(browser,options,test){
  const context=await browser.newContext({offline:true,acceptDownloads:true,...options});
  const page=await context.newPage();
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',m=>{
    if(m.type()==='error' && !/Error creating WebGL context/i.test(m.text()))errors.push(m.text().slice(0,480));
  });
  page.on('request',r=>{
    if(!/^(file|data|blob):/.test(r.url()))errors.push('Unexpected request '+r.url().slice(0,100));
  });
  page.setDefaultTimeout(20000);
  try{
    await page.goto(game);
    await page.waitForSelector('#stage[data-ready=yes]');
    await test(page);
    assert.deepEqual(errors,[]);
  }catch(e){
    console.error(test.name,await stage(page).catch(()=>null),await mirror(page).catch(()=>null),errors);
    throw e;
  }finally{await context.close()}
}
async function views(page){
  assert.equal((await stage(page)).render,'webgl');
  assert.equal((await stage(page)).hero,'m-ivory');
  await enter(page);
  assert.equal((await mirror(page)).look,'m-ivory');
  assert(await page.locator('#mPose').isHidden());
  const lights=new Set();
  for(let i=0;i<4;i++){
    await click(page,'#mLight');
    lights.add(await page.locator('#mLight').textContent());
  }
  assert.equal(lights.size,4);
  await page.keyboard.press('t');await raf(page);
  assert.equal((await mirror(page)).view,'triple');
  await page.keyboard.press('h');
  assert(await page.locator('#atelier').isHidden());
  await page.keyboard.press('Escape');
  assert(await page.locator('#atelier').isVisible());
  const rect=await page.locator('#orbitBox').boundingBox();
  await page.mouse.click(rect.x+rect.width/2,rect.y+.51*rect.height);
  await raf(page);
  const side=await mirror(page);
  assert.equal(side.view,'single');
  assert.equal(+side.yaw,90);
  await page.keyboard.press('r');
  await page.waitForFunction(y=>document.getElementById('mirror').dataset.yaw!==y,side.yaw);
  await page.keyboard.press('r');await raf(page);
  const stopped=(await mirror(page)).yaw;
  await raf(page);
  assert.equal((await mirror(page)).yaw,stopped);
  for(const sex of ['m','f']){
    await click(page,'#'+sex+'Choose');
    for(const yaw of sex==='m'?[88,.2]:[35.3,48.4,3.5]){
      await click(page,'#mSheet');
      assert.equal(+(await mirror(page)).yaw,yaw);
    }
    const home=sex==='m'?'red':'jade';
    for(const id of ['ink',home,'auto','ivory']){
      await click(page,'button[data-outfit='+id+']');
      assert.equal((await mirror(page)).look,sex+'-'+(id==='auto'?home:id));
      assert.equal(await page.locator('#mPose').isVisible(),sex==='f'&&id==='ivory');
    }
  }
  const drape='button[data-pose=drape]';
  await click(page,drape);
  const sliders=page.locator('#mSliders input[data-face]');
  assert.equal(await sliders.count(),10);
  const fill=sign=>sliders.evaluateAll((items,sign)=>{
    for(const [i,input] of items.entries()){
      input.value=sign*(i%2?-100:100);
      input.dispatchEvent(new Event('input',{bubbles:true}));
      input.dispatchEvent(new Event('change',{bubbles:true}));
    }
    return items.map(e=>+e.value)
  },sign);
  for(const sign of [-1,1]){
    const values=await fill(sign);
    await raf(page);
    assert.equal(values[0],sign*100);
    assert.equal(values[9],-sign*100);
  }
  await click(page,'#mReset');
  assert.deepEqual(await sliders.evaluateAll(v=>v.map(e=>+e.value)),Array(10).fill(0));
  assert.equal((await mirror(page)).pose,'drape');
  await page.keyboard.press('Escape');await raf(page);
  assert.equal((await stage(page)).hero,'m-ivory');
  await enter(page);
  await click(page,'#fChoose');
  assert.equal((await mirror(page)).pose,'default');
  await click(page,drape);
  await sliders.first().press('ArrowRight');await raf(page);
  const next=page.waitForEvent('download');
  await click(page,'#mExport');
  const dl=await next;
  const data=fs.readFileSync(await dl.path());
  assert.equal(data.toString('ascii',0,4),'glTF');
  assert.equal(data.readUInt32LE(8),data.length);
  const doc=JSON.parse(data.subarray(20,20+data.readUInt32LE(12)));
  assert.equal(doc.nodes[0].extras.pose,'drape');
  assert.equal(doc.animations[0].channels.length,3);
  assert.equal(doc.images.length,5);
  assert(doc.images.every(im=>im.bufferView!==undefined&&!im.uri));
  await click(page,'#mSave');
  await page.waitForSelector('#stage[data-hero=f-ivory][data-pose=drape]');
  await page.reload();
  await page.waitForSelector('#stage[data-ready=yes][data-hero=f-ivory][data-pose=drape]');
  await enter(page);
  assert.equal(await sliders.first().inputValue(),'1');
  await click(page,'button[data-pose=fold]');
  await click(page,'#mCancel');
  assert.equal((await stage(page)).pose,'drape');
  assert(await page.evaluate(()=>{
    const legacy=blank();
    delete legacy.appearance.f.drape;
    legacy.earned=42;legacy.beats=8;
    const a=parseSave(JSON.stringify(legacy));
    const b=looksNormalize({active:'x',m:{outfit:'jade',face:{jaw:999}},f:{drape:'true'}});
    return !a.appearance.f.drape && a.earned===42 && a.beats===8 &&
      b.active==='m' && b.m.outfit==='auto' && b.m.face.jaw===1 && !b.f.drape;
  }));
  console.log('OK · four lights, three views, turntable, wardrobe, face, export and reload');
  for(const scene of [1,2,3,0]){
    await page.waitForFunction(()=>!transitioning&&getComputedStyle(document.querySelector('#curtain')).opacity==='0');
    await page.keyboard.press('f');
    await page.waitForFunction(i=>+document.getElementById('stage').dataset.scene===i&&!transitioning,scene);
    await raf(page);
    if(scene===2)assert.equal((await stage(page)).porter,'m-ivory');
    if(scene===3)assert.equal((await stage(page)).monk,'f-ivory');
  }
  console.log('OK · four locations and both secondary roles');
}

async function geometry(page){
  const stats=await page.evaluate(async()=>{
    await portraitReady;
    const added=[];
    for(const sex of ['m','f'])for(const outfit of ['ivory','ink',sex==='m'?'red':'jade']){
      const modes=['studio','monk','porter'];
      if(sex==='f'&&outfit==='ivory')modes.push('drape');
      for(const mode of modes){
        const id=[sex,outfit,mode].join('-'),bake=ambientStore[id];
        if(!bake)throw Error('Missing preset '+id);
        const actor=makeHero(THREE,mode==='monk'?'sit':'stand',outfit,{
          sex,outfit,studio:mode==='studio'||mode==='drape',drape:mode==='drape',porter:mode==='porter'
        });
        try{
          const opaque=actor.children.filter(o=>!o.material.transparent);
          const count=opaque.reduce((n,o)=>n+o.geometry.attributes.position.count,0);
          if(actor.userData.ambient!==count || count!==bake.n.reduce((n,[,v])=>n+v,0) ||
             atob(bake.a).length!==Math.ceil(count/2))throw Error(id+' incomplete visibility');
          const lids=[];
          for(const obj of actor.children){
            const g=obj.geometry,n=g.attributes.position.count;
            for(const attr of [...Object.values(g.attributes),...Object.values(g.morphAttributes).flat()]){
              if(attr.count!==n)throw Error(obj.name+' attribute length');
              const v=attr.array;
              for(let j=0;j<v.length;j++)if(!Number.isFinite(v[j]))throw Error(id+' '+obj.name+' nonfinite');
            }
            const ix=g.index.array;
            for(let j=0;j<ix.length;j++)if(ix[j]>=n)throw Error(id+' index range');
            if(g.morphAttributes.position)lids.push(obj);
          }
          if(lids.length!==3)throw Error(id+' incomplete blink');
          actor.userData.step(2.17,0,1);
          if(!lids.every(obj=>Number.isFinite(obj.morphTargetInfluences[0])))throw Error(id+' blink');
          added.push([id,count,actor.userData.triangles]);
        }finally{releaseActor(actor)}
      }
    }
    return added;
  });
  assert.equal(stats.length,19);
  console.log('OK ·',stats.length,'meshes × role and outfit,',stats.reduce((n,r)=>n+r[1],0),'vertices with visibility');
}
async function mobile(page){
  await page.waitForFunction(()=>!initial&&!transitioning);
  await page.locator('#mirrorOpen').tap();
  await page.waitForSelector('#mirror[data-ready=WebGL]');
  await page.locator('#fChoose').tap();
  await page.locator('button[data-pose=drape]').tap();
  await page.locator('#mTriple').tap();
  await raf(page);
  assert.equal((await mirror(page)).view,'triple');
  assert.equal((await mirror(page)).pose,'drape');
  for(const viewport of [{width:390,height:844},{width:844,height:390}]){
    await page.setViewportSize(viewport);
    await raf(page);
    const clipped=await page.evaluate(()=>{
      const ids=['mHide','mExport','mWide','mTriple','mChoose','fChoose','mSave','mCancel','orbitBox'];
      return ids.filter(s=>{
        const r=document.getElementById(s).getBoundingClientRect();
        return r.width<1||r.height<1||r.x<-.5||r.y<-.5||r.right>innerWidth+.5||r.bottom>innerHeight+.5;
      })
    });
    assert.deepEqual(clipped,[]);
    await page.locator('#mHide').tap();await raf(page);
    assert(await page.locator('#atelier').isHidden());
    await page.locator('#mHide').tap();await raf(page);
    assert(await page.locator('#atelier').isVisible());
  }
  await page.locator('#mSave').tap();
  await page.waitForSelector('#stage[data-hero=f-ivory][data-pose=drape]');
  console.log('OK · touch and controls at 390x844 and 844x390 in desktop Chrome emulation');
}
async function fallback(page){
  assert.equal((await stage(page)).render,'still');
  await enter(page);
  assert.equal((await mirror(page)).ready,'flat');
  assert(await page.locator('#viewBar').isHidden());
  for(const sex of ['m','f']){
    await click(page,'#'+sex+'Choose');
    for(const outfit of [sex==='m'?'red':'jade','ink','ivory']){
      await click(page,'button[data-outfit='+outfit+']');
      assert(await page.locator('#mPose').isHidden());
      assert(await page.locator('#stillRole').evaluate(async el=>{
        await el.decode();return el.naturalWidth>400&&el.naturalHeight>600;
      }));
    }
  }
  await click(page,'#mSave');
  assert.equal(await page.evaluate(()=>S.appearance.active),'f');
  console.log('OK · WebGL disabled, all six offline portraits decode and appearance saves');
}

(async()=>{
  const only=process.argv.slice(2);
  for(const test of [views,geometry,mobile,fallback]){
    if(only.length&&!only.includes(test.name))continue;
    const browser=await launch(test===fallback?['--disable-webgl']:[]);
    try{
      await inGame(browser,test===mobile?{viewport:{width:390,height:844},isMobile:true,hasTouch:true}:
        {viewport:{width:1412,height:874}},test);
    }finally{await browser.close()}
  }
  if(only.some(t=>!['views','geometry','mobile','fallback'].includes(t)))throw Error('Unknown test');
})().catch(e=>{console.error(e);process.exitCode=1})
