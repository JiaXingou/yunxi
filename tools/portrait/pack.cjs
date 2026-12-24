/** Replace the generated portrait payload without rebuilding the rest of Yunxi. */
const fs = require('node:fs');
const path = require('node:path');
const dir = process.argv[2];
const game = path.resolve(__dirname, '../../云息.html');
const data = JSON.parse(fs.readFileSync(path.join(dir,'head.json'),'utf8'));
const html = fs.readFileSync(game,'utf8');
// The release HTML is also the source of the finished UV maps for a
// geometry-only rebuild. No original portrait or network access is needed.
const stored = process.argv.includes('--reuse-maps') ?
  JSON.parse(html.match(/^const portraitMaps=(.*);$/m)?.[1] ?? 'null') : null;
const atlas = {};
for(const sex of ['m','f']) {
  const bytes = process.argv.includes('--reuse-maps') ?
    Buffer.from(stored?.[sex]?.split(',')[1] || '', 'base64') :
    fs.readFileSync(path.join(dir,sex+'.webp'));
  if(bytes.toString('ascii',0,4)!=='RIFF' || bytes.toString('ascii',8,12)!=='WEBP' ||
     bytes.readUInt32LE(4)+8!==bytes.length)throw Error('Invalid UV texture for '+sex);
  atlas[sex] = 'data:image/webp;base64,' + bytes.toString('base64');
}
const tag = /\/\* begin Yunxi portraits \*\/[\s\S]*?\/\* end Yunxi portraits \*\//;
if (!tag.test(html)) throw Error('Portrait data markers missing');
const payload = [
  '/* begin Yunxi portraits */',
  'const portraitTable='+JSON.stringify(data)+';',
  'const portraitMaps='+JSON.stringify(atlas)+';',
  '/* end Yunxi portraits */'
].join('\n');
fs.writeFileSync(game,html.replace(tag,()=>payload));
