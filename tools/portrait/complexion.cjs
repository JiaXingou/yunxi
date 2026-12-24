/**
 * UV bake for the Yunxi head mesh. Input is the paired 1254-square neutral skin
 * studies, NOT the user turnarounds. Coordinates refer to the R5 orbital plane
 * in mm. Discard the eyes, hair, ears, cast edges and the background. The other
 * side of the UV chart terminates in a flat patch for the ears / neck.
 *
 * node complexion.cjs <source-folder> <build-folder>    (requires sharp)
 */
const sharp = require('sharp');
const fs = require('node:fs');
const path = require('node:path');
const [source, dest] = process.argv.slice(2);
const clamp = v => Math.max(0, Math.min(1, v));
const smooth = t => { t = clamp(t); return t * t * (3 - 2 * t); };
const bell = t => Math.exp(-t*t);
const mix = (x,y,t) => x + (y-x)*t;

async function bake(sex) {
  const f = sex === 'f';
  const {data, info} = await sharp(path.join(source,sex+'.png')).removeAlpha().raw().toBuffer({resolveWithObject:true});
  if (info.width !== 1254 || info.height !== 1254 || info.channels !== 3) throw Error('Unexpected complexion source');
  const size = 1280;
  const atlas = Buffer.alloc(size*size*3);
  const skin = f ? [238,211,203] : [226,194,176];
  const mean = f ? [209,174,164] : [196,157,138];
  const sample = (u,v,c) => {
    const x=Math.floor(u),y=Math.floor(v), b=3*(x+y*1254)+c;
    return mix(mix(data[b],data[b+3],u-x),mix(data[b+3762],data[b+3765],u-x),v-y);
  };
  for (let row=0;row<size;row++) for (let col=0;col<size;col++) {
    const x=((col+.5)/size-.5)*200, a=Math.abs(x), y=76-(row+.5)/size*200;
    const idx=(row*size+col)*3;
    const corner=63.5-12*smooth((-y-60)/35)-20*smooth((-y-91)/19)-12*smooth((y-15)/45);
    const edge=Math.min(corner,(f?66:61)-14*smooth((-y-38)/46)-16*smooth((-y-80)/21)-(f?5:9)*smooth((y-1)/27));
    // Keep side light and the original silhouette out of the jaw and temple.
    const cheek=63-13*smooth((-y-24)/39)-18*smooth((-y-46)/40)-14*smooth((-y-76)/24);
    const cover=smooth((Math.min(cheek,edge)-a)/(8+8*smooth((-y-29)/39)))*smooth((55-y)/18)*smooth((y+103)/15);
    if (!cover) {
      atlas[idx]=skin[0]; atlas[idx+1]=skin[1]; atlas[idx+2]=skin[2]; continue;
    }
    const seam=f ? -67.58+.93*bell((a-8)/6)+.44*bell((a-17)/5) : -70.97-.55*bell((a-21)/4);
    const lips=bell((y-seam)/13)*smooth((30-a)/8);
    const nose=bell((y+(f?43:47))/11)*smooth((20-a)/8);
    let u=(f?631:637)+x*(f?6.02:5.82);
    let v=(f?526:480)-y*(f?6.23:6.07);
    v+=nose*(f?5:6);
    u+=x*nose*(f?.45:.62);
    // Follow the actual lip crease and the transition through the commissures.
    u=mix(u,(f?634:641)+x*(f?6.36:5.55),lips);
    const redLine=f?953-3*bell((a-6)/3.6)+3.5*smooth((a-9)/7):921-3*bell((a-7)/4.4)+3*smooth((a-11)/8);
    v=mix(v,redLine-(y-seam)*(f?6.42:6.95),lips);
    // Refit brow height and thickness; avoid pulling the lower brow into the lid.
    const sourceArch=f?419+26*bell((a-13)/12)+16*bell((a-59)/9):
                           392+53*smooth((49-a)/36)-5*bell((a-49)/10);
    const arch=f?18.7-3.1*bell((a-14)/12)-2*bell((a-60)/9):12.1+5.26*smooth((a-12)/36);
    const brow=smooth((a-4)/6)*smooth((y-5.0)/5.5)*smooth((34-y)/9);
    u=mix(u,(f?630:636)+x*(f?6.27:6.35),brow);
    v=mix(v,Math.min(f?484:451,sourceArch-(y-arch)*(f?6.64:9.12)),brow);
    const orbit=smooth((a-8)/9)*smooth(((f?57:55)-a)/7)*smooth((y+17)/8)*smooth((arch-y-1.8)/(f?5.9:3.8));
    const t=clamp((a-17)/(f?33:31));
    const arc=Math.pow(Math.sin(Math.PI*t),.76);
    const crease=-4.08+3.6*t+(f?5.14:5.11)*arc;
    const bottom=-4.55+3.55*t-2.65*arc;
    // Fill the orbital bed with a soft warm, low-frequency eye shadow.
    // Details within the opening come exclusively from the 3D eye surfaces.
    const upperShade=bell((y-crease-1.8)/5.1)*(f?.84:.92);
    const fold=bell((y-crease-3)/.79)*arc;
    const lowerShade=bell((y-bottom+1.19)/3.5)*(.68+.32*arc);
    const sheen=bell((y-bottom+3.2)/1.87)*arc;
    const roll=bell((y-bottom+6.3)/1.95)*arc;
    const strength=.68+.345*brow+.265*lips;
    for (let c=0;c<3;c++) {
      let raw=sample(u,v,c);

      let delta=(raw-mean[c])*strength;
      // Preserve a soft vascular gradient at the canthi and beneath the lid.
      const tint=(c===0?29:43)*upperShade+(c===0?24:37)*lowerShade-7*sheen+13*fold+11*roll;
      delta=mix(delta, -tint-5+1.9*Math.cos(x*15.73+y*61.12),orbit);
      delta-=lips*(c===0?6:(f?29:21))*bell((y-seam)/5.87)*smooth(((f?24:25)-a)/7);
      delta+=bell((a-0)/5)*bell((y-seam+1.1)/2)*(c===0?5:1);
      delta+=bell((a-35)/19)*bell((y+28)/16)*(c===0?4:c===1?-5:-2);
      delta+=bell((a-13)/22)*bell((y+21)/29)*(c===0?0:-2);
      delta+=nose*(c===0?7:6)*bell((y+(f?44:48))/3.5);
      atlas[idx+c]=Math.round(clamp((skin[c]+cover*delta)/255)*255);
    }
  }
  const surface=sharp(atlas,{raw:{width:size,height:size,channels:3}});
  await surface.webp({quality:96,effort:6,smartSubsample:true}).toFile(path.join(dest,sex+'.webp'));
}
Promise.all(['m','f'].map(bake)).catch(e=>{ console.error(e); process.exitCode=1; });
