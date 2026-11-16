import {readFile,writeFile} from 'node:fs/promises';
import {gunzipSync} from 'node:zlib';
import {originalPoint,nativeCell} from '../data/atlas-landslide-site/point-engine.mjs';
const cases=JSON.parse(gunzipSync(await readFile(new URL('./fixtures/point-engine-cases.json.gz',import.meta.url))));
const mismatches=[];
for(let i=0;i<cases.cases.length;i++){
  const sample=cases.cases[i],point=originalPoint(new Uint8Array(Buffer.from(sample.wkb,'base64')));
  if(sample.point===null){if(point!==null)mismatches.push(i);continue;}
  if(!point||Math.abs(point[0]-sample.point[0])>1e-10||Math.abs(point[1]-sample.point[1])>1e-10||nativeCell(...point,cases.grid)!==sample.cell)mismatches.push(i);
}
const result={status:mismatches.length?'failed':'passed',cases:cases.cases.length,point_and_native_cell_mismatches:mismatches,
  reference:'GEOS point_on_surface on original WKB; original landslide TIFF containing cell; invalid / unsupported geometry rejected',
  scope:'Browser JSTS parity on 5,033 retained reference and synthetic fixtures; no independent hazard accuracy validation'};
await writeFile(new URL('../results/atlas/point-engine-parity.json',import.meta.url),JSON.stringify(result,null,2)+'\n');
if(mismatches.length)throw new Error(JSON.stringify(result));
console.log(JSON.stringify(result));
