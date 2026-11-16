import {Map as GLMap,NavigationControl,ScaleControl,AttributionControl,Popup,addProtocol,setWorkerUrl,setWorkerCount} from 'maplibre-gl';
import {Protocol} from 'pmtiles';

const data=JSON.parse(document.getElementById('atlas-data').textContent);
const byCountry=new Map(data.countries.map(c=>[c.iso3,c]));
const labels=['High','Medium','Low','Very low','Unknown'];
const colors=['#b64b36','#d69a38','#dfcc7d','#749b9e','#8e949b'];
const ranks=[4,3,2,1,255];
const classNames={high:'High',medium:'Medium',low:'Low',very_low:'Very low',unknown:'Unknown',medium_high:'Medium + high'};
const number=new Intl.NumberFormat('en-US'),names=new Intl.DisplayNames(['en'],{type:'region'});
const $=id=>document.getElementById(id);
const controls=[...document.querySelectorAll('button,select,input')];
controls.forEach(control=>control.disabled=true);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const state={country:'WORLD',hazard:'medium_high',metric:'share',pointClass:-1,layers:{country:true,hazard:true,buildings:true,points:true,basemap:true}};
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
let mapReady=false,sgpBuffer,sgpView,sgpFeatures,selectedRecord,recordPopup;
let pointWorker,queryId=0,queryBusy=false,pendingSelection=null,queryTimer,lastQueryKey='',lastBounds,lastReceipt;
let remotePoints=new Map(),cellRequest=0,inspection=0;
const empty=()=>({type:'FeatureCollection',features:[]});
const world=window.topojson.feature(data.world,data.world.objects.features);
for(const f of world.features){f.properties.id=data.display_id_aliases[f.properties.id]||f.properties.id;f.id=f.properties.id;}
const name=c=>c?names.of(c.alpha2)||c.name:'Global';
const active=()=>state.country==='WORLD'?data.global_record:byCountry.get(state.country);
const percent=(v,n)=>n>0?(v>0&&v/n*100<.01?'<0.01%':`${(v/n*100).toFixed(2)}%`):'—';
const selectedCount=r=>state.hazard==='medium_high'?r.counts.medium+r.counts.high:r.counts[state.hazard];
const cForRank=v=>v===4?0:v===3?1:v===2?2:v===1?3:4;
function toast(text){$('toast').textContent=text;$('toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').hidden=true,4500);}
function status(text){$('load-status').textContent=text;}
async function jsonRequest(url,options){const r=await fetch(url,options);if(!r.ok)throw new Error(`Local hazard service returned ${r.status}`);return r.json();}
async function classify(points){const result=await jsonRequest('/api/classify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({points})});if(result.points.length!==points.length)throw new Error('Incomplete local hazard response');return result.points;}
function from64(text){const raw=atob(text),b=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)b[i]=raw.charCodeAt(i);return b;}
const coreReady=(async()=>{const bytes=from64(data.sgp_payload);sgpBuffer=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();if(sgpBuffer.byteLength!==data.sgp_count*40)throw new Error('Retained Singapore point payload length mismatch');sgpView=new DataView(sgpBuffer);})();
function sgpId(n){const raw=[...new Uint8Array(sgpBuffer,n*40,16)].map(b=>b.toString(16).padStart(2,'0')).join('');return`${raw.slice(0,8)}-${raw.slice(8,12)}-${raw.slice(12,16)}-${raw.slice(16,20)}-${raw.slice(20)}`;}
function cellAt(x,y){const col=Math.floor((x-data.grid.x)/data.grid.dx),row=Math.floor((y-data.grid.y)/data.grid.dy);return col>=0&&col<data.grid.width&&row>=0&&row<data.grid.height?row*data.grid.width+col:-1;}
function cellBounds(cell){const row=Math.floor(cell/data.grid.width),col=cell%data.grid.width;return[data.grid.x+col*data.grid.dx,data.grid.y+(row+1)*data.grid.dy,data.grid.x+(col+1)*data.grid.dx,data.grid.y+row*data.grid.dy];}
function cellFeature(cell){const[w,s,e,n]=cellBounds(cell);return{type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[[[w,s],[e,s],[e,n],[w,n],[w,s]]]}};}
const pmProtocol=new Protocol();addProtocol('pmtiles',pmProtocol.tile);
setWorkerCount(2);setWorkerUrl(URL.createObjectURL(new Blob([window.ATLAS_MAP_WORKER],{type:'text/javascript'})));
const map=new GLMap({container:'map',style:data.basemap_style,center:[15,22],zoom:1.1,minZoom:0,maxZoom:22,dragRotate:false,pitchWithRotate:false,renderWorldCopies:true,attributionControl:false,canvasContextAttributes:{preserveDrawingBuffer:true}});
map.touchZoomRotate.disableRotation();
map.addControl(new NavigationControl({showCompass:false}),'top-right');
map.addControl(new ScaleControl({maxWidth:120,unit:'metric'}),'bottom-left');
map.addControl(new AttributionControl({compact:true,customAttribution:'<a href="https://www.openstreetmap.org/copyright" target="_blank">© OpenStreetMap</a> · <a href="https://docs.overturemaps.org/attribution/" target="_blank">© Overture</a> · World Bank / Arup · geoBoundaries'}),'bottom-right');
window.atlasDebug={map,state,get remotePoints(){return remotePoints},get selectedRecord(){return selectedRecord},get lastReceipt(){return lastReceipt}};
const classColors=['match',['get','c'],0,colors[0],1,colors[1],2,colors[2],3,colors[3],colors[4]];
function colorExpression(){return['interpolate',['linear'],['coalesce',['get','v'],0],0,'#f3eddf',state.metric==='share'?25:2.5,'#e6c68c',state.metric==='share'?50:5,'#dca454',state.metric==='share'?75:7.5,'#c77c3e',state.metric==='share'?100:9.5,'#aa4c30'];}
function countryValue(c){return c.total>0?(state.metric==='share'?100*selectedCount(c)/c.total:Math.log10(selectedCount(c)+1)):null;}
function locatorData(){const shown=new Set(world.features.map(f=>f.properties.id));return{type:'FeatureCollection',features:data.countries.filter(c=>!shown.has(c.iso3)&&c.locator).map(c=>({type:'Feature',properties:{id:c.iso3,v:countryValue(c)},geometry:{type:'Point',coordinates:c.locator}}))};}
function countryData(){for(const f of world.features){const c=byCountry.get(f.properties.id);f.properties.hasData=!!c&&c.total>0;f.properties.v=c?countryValue(c):null;}if(mapReady)map.getSource('country-locators').setData(locatorData());return world;}
function updateSummary(){
  const r=active(),title=state.country==='WORLD'?'Global':name(r),count=selectedCount(r);
  $('summary-title').textContent=title;$('summary-status').textContent='Complete fixed run';
  $('summary-value').textContent=state.metric==='share'?percent(count,r.total):number.format(count);
  $('summary-context').textContent=`${classNames[state.hazard]} · ${number.format(count)} of ${number.format(r.total)} mapped building records`;
  $('coverage-context').textContent=`Hazard coverage ${percent(r.assessed,r.total)} · Unknown included`;
  $('class-stack').replaceChildren();$('class-table').replaceChildren();
  for(let i=0;i<5;i++){
    const count=r.counts[data.classes[i]],span=document.createElement('span');span.style.background=colors[i];span.style.flex=count||0;$('class-stack').append(span);
    const row=document.createElement('button');row.className='class-row';row.type='button';row.setAttribute('aria-pressed',String(state.hazard===data.classes[i]));
    row.innerHTML=`<span class="class-label"><i class="swatch" style="background:${colors[i]}"></i><span>${labels[i]}</span></span><span class="count">${number.format(count)}</span><span class="share">${percent(count,r.total)}</span>`;
    row.addEventListener('click',()=>{state.hazard=data.classes[i];state.pointClass=i;$('hazard-select').value=state.hazard;refreshExposure();});$('class-table').append(row);
  }
  $('map-title').textContent=state.country==='WORLD'?'Global building landslide-hazard exposure':`${name(r)} · Building landslide-hazard exposure`;
  $('map-kicker').textContent=`${state.country==='WORLD'?'GLOBAL ATLAS':state.country} / WORLD BANK · ARUP 2020`;
  positionStatus();
}
function positionStatus(){const heading=$('map-title').parentElement;$('load-status').style.top=`${heading.offsetTop+heading.offsetHeight+18}px`;}
window.addEventListener('resize',positionStatus);
function updateLegend(){
  if(map.getZoom()<7){$('legend').innerHTML=`<div class="legend-title">${classNames[state.hazard]} · ${state.metric==='share'?'share of mapped buildings':'building count (log scale)'}</div><div class="gradient"></div><div class="gradient-labels"><span>${state.metric==='share'?'0%':'0'}</span><span>${state.metric==='share'?'50%':'100k'}</span><span>${state.metric==='share'?'100%':'1B+'}</span></div><div class="legend-note">Unknown remains in the denominator. Grey: outside the fixed country roster.</div>`;return;}
  $('legend').innerHTML=`<div class="legend-title">Original landslide classes · building points and native cells</div><div class="legend-categories"><button class="legend-filter ${state.pointClass===-1?'active':''}" data-class="-1" aria-pressed="${state.pointClass===-1}">All</button><button class="legend-filter ${state.pointClass===-2?'active':''}" data-class="-2" aria-pressed="${state.pointClass===-2}">Medium + high</button>${labels.map((label,i)=>`<button class="legend-filter ${state.pointClass===i?'active':''}" data-class="${i}" aria-pressed="${state.pointClass===i}"><i class="swatch" style="background:${colors[i]}"></i>${label}${i===4?' · NoData / outside':''}</button>`).join('')}</div><div class="legend-note">Filters apply to points. Original ~1 km cells remain visible for context. Grey hatch = publisher NoData 255.</div>`;
  $('legend').querySelectorAll('[data-class]').forEach(b=>b.addEventListener('click',()=>{state.pointClass=Number(b.dataset.class);updatePoints();updateLegend();saveView();}));
}
function layer(id,visible){if(map.getLayer(id))map.setLayoutProperty(id,'visibility',visible?'visible':'none');}
function updateLayers(){if(!mapReady)return;for(const id of ['country-fill','country-locators','country-borders'])layer(id,state.layers.country);for(const id of ['hazard-raster','hazard-fill','hazard-unknown','hazard-outline'])layer(id,state.layers.hazard);for(const id of ['building-fill','building-line'])layer(id,state.layers.buildings);layer('points',state.layers.points);for(const id of data.basemap_layer_ids)layer(id,state.layers.basemap);updateNativeCells();updatePoints();}
function worldBounds(){const b=map.getBounds();return[Math.max(-180,b.getWest()),Math.max(-85.0511,b.getSouth()),Math.min(180,b.getEast()),Math.min(85.0511,b.getNorth())];}
const intersects=(a,b)=>a[0]<=b[2]&&a[2]>=b[0]&&a[1]<=b[3]&&a[3]>=b[1];
const within=(b,x,y)=>x>=b[0]&&x<b[2]&&y>=b[1]&&y<b[3];
const area=b=>Math.max(0,(b[2]-b[0])*111.32*Math.cos((b[1]+b[3])/2*Math.PI/180)*(b[3]-b[1])*111.32);
function buildSGP(){if(sgpFeatures)return;sgpFeatures=[];for(let i=0;i<data.sgp_count;i++){const o=i*40;sgpFeatures.push({type:'Feature',id:i+1,properties:{n:i,c:cForRank(sgpView.getUint8(o+36)),cell:sgpView.getInt32(o+32,true),kind:'sgp'},geometry:{type:'Point',coordinates:[sgpView.getFloat64(o+16,true),sgpView.getFloat64(o+24,true)]}});}}
function updatePoints(){
  if(!mapReady||!sgpView)return;const bounds=worldBounds(),features=[],sgpIds=new Set();let original=0;
  const included=c=>state.pointClass===-1||(state.pointClass===-2?c<=1:c===state.pointClass);
  const dedup=remotePoints.size&&lastBounds&&intersects(lastBounds,[103.60,1.15,104.42,1.48]);
  if(state.layers.points&&map.getZoom()>=9&&intersects(bounds,[103.60,1.15,104.42,1.48])){
    buildSGP();for(const f of sgpFeatures){const[x,y]=f.geometry.coordinates;if(within(bounds,x,y)){original++;if(dedup)sgpIds.add(sgpId(f.properties.n));if(included(f.properties.c))features.push(f);}}
  }
  if(state.layers.points&&map.getZoom()>=9)for(const p of remotePoints.values())if(within(bounds,p.x,p.y)&&!sgpIds.has(p.id)){
    original++;if(included(p.c))features.push({type:'Feature',id:p.id,properties:{id:p.id,kind:'remote',cell:p.cell,c:p.c},geometry:{type:'Point',coordinates:[p.x,p.y]}});
  }
  map.getSource('points').setData({type:'FeatureCollection',features});
  $('viewport-status').textContent=map.getZoom()<9?`Global inventory: ${number.format(data.source_unique_records)} mapped building records`:`Original points in view: ${number.format(original)}${state.pointClass!==-1?` · Filtered: ${number.format(features.length)} (${state.pointClass===-2?'Medium + high':labels[state.pointClass]})`:''} · Window counts are not national totals`;
  document.body.dataset.visiblePoints=String(features.length);
}
async function updateNativeCells(){
  if(!mapReady)return;const seq=++cellRequest;
  if(map.getZoom()<10||!state.layers.hazard){map.getSource('hazard-cells').setData(empty());return;}
  try{const result=await jsonRequest('/api/cells?bbox='+worldBounds().join(','));if(seq===cellRequest)map.getSource('hazard-cells').setData(result);}
  catch(error){if(seq===cellRequest)status(`Native cell outlines unavailable: ${error.message}. Source tiles remain separate.`);}
}
function clearSelection(){inspection++;selectedRecord=null;recordPopup?.remove();map.getSource('selected-cell').setData(empty());map.getSource('selected-point').setData(empty());$('inspector-title').textContent='Select a feature';$('inspector-body').textContent='Select a country, original building point or native hazard cell.';$('clear-selection').hidden=true;$('export-record').hidden=true;}
function recordDisplay(record){
  selectedRecord=record;inspection++;$('clear-selection').hidden=false;$('export-record').hidden=false;
  const source=record.source_value,reason=record.cell<0?'Outside original raster extent':source===255?'Publisher NoData = 255':'Original source class';
  $('inspector-title').textContent=record.id?'Original building point':'Native landslide-hazard cell';
  $('inspector-body').innerHTML=`<div class="record-kind">${record.id?'ORIGINAL BUILDING POINT':'NATIVE HAZARD CELL'}</div>${record.id?`<div class="record-id">${esc(record.id)}</div>`:''}<div class="record-meta"><div>Hazard class <strong>${labels[record.c]}</strong></div><div>${reason}</div><div>Longitude <strong>${record.x.toFixed(8)}</strong> · Latitude <strong>${record.y.toFixed(8)}</strong></div><div>Native cell <strong>${record.cell<0?'Outside extent':record.cell}</strong>${record.cell>=0?` · row ${Math.floor(record.cell/data.grid.width)} / column ${record.cell%data.grid.width}`:''}</div>${record.id?`<div>${record.kind==='sgp'?'Retained Singapore calculation point':'Original GeoParquet window point'} · Full, unclipped polygon</div>`:''}</div><div class="record-values"><div><span>Original source value</span><strong>${source??'Outside extent'}</strong></div><div><span>Source model</span><strong>WB / Arup 2020</strong></div></div>`;
  map.getSource('selected-cell').setData(record.cell<0?empty():{type:'FeatureCollection',features:[cellFeature(record.cell)]});
  map.getSource('selected-point').setData(record.id?{type:'FeatureCollection',features:[{type:'Feature',properties:{},geometry:{type:'Point',coordinates:[record.x,record.y]}}]}:empty());
  recordPopup?.remove();
  if($('atlas').classList.contains('presentation')||$('atlas').classList.contains('panel-hidden')){
    const node=document.createElement('div');node.className='point-popup';node.innerHTML=`<strong>${labels[record.c]} landslide hazard</strong><div>${reason}</div>${record.id?`<div class="record-id">${esc(record.id)}</div>`:''}`;
    const button=document.createElement('button');button.textContent='View source record';button.addEventListener('click',()=>{$('atlas').classList.remove('panel-hidden','presentation');$('panel-button').setAttribute('aria-expanded','true');$('present-button').setAttribute('aria-pressed','false');$('present-button').textContent='Present';map.resize();$('inspector').scrollIntoView({block:'nearest'});recordPopup.remove();});node.append(button);recordPopup=new Popup({offset:12,maxWidth:'280px'}).setLngLat([record.x,record.y]).setDOMContent(node).addTo(map);
  }else $('inspector').scrollIntoView({block:'nearest',behavior:reduced?'auto':'smooth'});
}
function inspectFeature(f){if(f.properties.kind==='sgp'){const n=Number(f.properties.n),o=n*40,v=sgpView.getUint8(o+36);recordDisplay({id:sgpId(n),x:sgpView.getFloat64(o+16,true),y:sgpView.getFloat64(o+24,true),cell:sgpView.getInt32(o+32,true),source_value:v,c:cForRank(v),kind:'sgp',release:data.release});}else{const p=remotePoints.get(f.properties.id);if(p)recordDisplay({...p,kind:'remote',release:data.release,query_receipt:lastReceipt});}}
function createPointWorker(){
  if(pointWorker)return;pointWorker=new Worker(URL.createObjectURL(new Blob([window.ATLAS_POINT_WORKER],{type:'text/javascript'})));
  pointWorker.onmessage=async event=>{
    const message=event.data;if(message.id!==queryId)return;
    if(message.type==='progress'){status(message.message);return;}
    if(message.type==='error'){queryBusy=false;pendingSelection=null;lastQueryKey='';status(`Original points unavailable: ${message.message}. Zoom further to retry.`);return;}
    try{
      const values=await classify(message.points.map(p=>[p.x,p.y]));if(message.id!==queryId)return;
      remotePoints=new Map(message.points.map((p,i)=>[p.id,{...p,...values[i]}]));lastReceipt={...message.receipt,hazard_source_sha256:data.hazard_source_sha256,classification:'original containing source cell; NoData 255 preserved'};lastBounds=message.bounds;queryBusy=false;updatePoints();
      status(`Loaded ${number.format(message.points.length)} original window points · ${(message.receipt.transferred/1048576).toFixed(1)} MB · ${message.receipt.seconds.toFixed(1)} s · not a national count`);
      if(pendingSelection){const p=remotePoints.get(pendingSelection);pendingSelection=null;if(p)recordDisplay({...p,kind:'remote',release:data.release,query_receipt:lastReceipt});else status('This footprint’s original point was not retrieved. Its tile geometry is an inspection preview.');}
    }catch(error){queryBusy=false;pendingSelection=null;lastQueryKey='';status(`Original-point classification unavailable: ${error.message}`);}
  };
  pointWorker.onerror=event=>{queryBusy=false;pendingSelection=null;lastQueryKey='';status(`Original-point reader error: ${event.message}`);};
}
function requestOriginals(bounds,selectedId=null){if(!mapReady||!state.layers.points)return;const key=bounds.map(v=>v.toFixed(5)).join(',');if(key===lastQueryKey&&!selectedId)return;lastQueryKey=key;createPointWorker();queryBusy=true;pendingSelection=selectedId;queryId++;pointWorker.postMessage({id:queryId,bounds,selectedId,files:data.fragments});status('Reading original building geometry for this window…');}
function scheduleOriginals(){
  clearTimeout(queryTimer);if(!mapReady||!state.layers.points||pendingSelection)return;const bounds=worldBounds();
  if(map.getZoom()<15||area(bounds)>16){if(!queryBusy)status(state.country==='SGP'&&map.getZoom()>=9?'All 232,804 Singapore calculation points are retained locally. Zoom in to inspect individual records.':map.getZoom()<7?'Choose a country; zoom in to see original hazard cells and buildings.':'Zoom to a neighbourhood (window ≤16 km²) to load original building points automatically.');return;}
  if(lastBounds&&bounds[0]>=lastBounds[0]&&bounds[1]>=lastBounds[1]&&bounds[2]<=lastBounds[2]&&bounds[3]<=lastBounds[3])return;
  if(state.country==='SGP'&&bounds[0]>=103.68&&bounds[2]<=103.99&&bounds[1]>=1.25&&bounds[3]<=1.43){status('All Singapore calculation points are retained locally. Native hazard cells preserve source NoData.');return;}
  queryTimer=setTimeout(()=>requestOriginals(bounds),850);
}
function cityOptions(){const select=$('city-select');select.replaceChildren();const first=document.createElement('option');first.value='';first.textContent='Choose a city';select.append(first);data.cities.forEach((c,i)=>{if(state.country!=='WORLD'&&c.country!==state.country)return;const option=document.createElement('option');option.value=String(i);option.textContent=`${c.english} · ${name(byCountry.get(c.country))}`;select.append(option);});}
function showWorld(duration=850){map.fitBounds([[-175,-57],[180,82]],{padding:{top:80,bottom:80,left:innerWidth>760&&!$('atlas').classList.contains('panel-hidden')?365:20,right:45},maxZoom:1.3,duration:reduced?0:duration});}
function selectCountry(iso,move=true){state.country=iso;state.pointClass=-1;$('country-select').value=iso;$('sidebar').scrollTop=0;cityOptions();updateSummary();if(mapReady){clearSelection();map.getSource('countries').setData(countryData());updateLegend();updatePoints();if(move){if(iso==='WORLD')showWorld();else{let[w,s,e,n]=byCountry.get(iso).bounds;if(e-w<.03){w-=.025;e+=.025;}if(n-s<.03){s-=.025;n+=.025;}map.fitBounds([[w,s],[e,n]],{padding:{top:100,bottom:90,left:innerWidth>760&&!$('atlas').classList.contains('panel-hidden')?370:35,right:70},maxZoom:13,duration:reduced?0:1000});}}}saveView();}
function refreshExposure(){updateSummary();if(mapReady){map.getSource('countries').setData(countryData());map.setPaintProperty('country-fill','fill-color',['case',['get','hasData'],colorExpression(),'#c4cec2']);map.setPaintProperty('country-locators','circle-color',colorExpression());updatePoints();updateLegend();}saveView();}
function cameraInfo(){const c=map.getCenter();$('coordinates').textContent=`${c.lng.toFixed(5)}°, ${c.lat.toFixed(5)}° · z${map.getZoom().toFixed(1)}`;}
function saveView(){if(!mapReady)return;const c=map.getCenter(),params=new URLSearchParams({view:`${c.lng.toFixed(5)},${c.lat.toFixed(5)},${map.getZoom().toFixed(2)}`,country:state.country,hazard:state.hazard,metric:state.metric,points:String(state.pointClass),layers:Object.keys(state.layers).filter(k=>state.layers[k]).join(',')});history.replaceState(null,'','#'+params.toString());}
function restoreView(){
  const params=new URLSearchParams(location.hash.slice(1)),country=params.get('country');if(country==='WORLD'||byCountry.has(country))state.country=country;
  if(classNames[params.get('hazard')])state.hazard=params.get('hazard');if(['share','count'].includes(params.get('metric')))state.metric=params.get('metric');
  const filter=Number(params.get('points'));if(params.has('points')&&Number.isInteger(filter)&&filter>=-2&&filter<=4)state.pointClass=filter;
  if(params.has('layers'))for(const k of Object.keys(state.layers))state.layers[k]=params.get('layers').split(',').includes(k);
  $('country-select').value=state.country;$('hazard-select').value=state.hazard;$('metric-select').value=state.metric;for(const key of Object.keys(state.layers))$('layer-'+key).checked=state.layers[key];cityOptions();
  const raw=(params.get('view')||'').split(',').map(Number);if(raw.length===3&&raw.every(Number.isFinite)&&Math.abs(raw[0])<=180&&Math.abs(raw[1])<=85&&raw[2]>=0&&raw[2]<=22)map.jumpTo({center:raw.slice(0,2),zoom:raw[2]});else showWorld(0);
}
map.on('load',async()=>{
  try{
    await coreReady;restoreView();
    map.addSource('countries',{type:'geojson',data:countryData()});
    map.addLayer({id:'country-fill',type:'fill',source:'countries',paint:{'fill-color':['case',['get','hasData'],colorExpression(),'#c4cec2'],'fill-opacity':['interpolate',['linear'],['zoom'],5,.83,7,0]}});
    map.addLayer({id:'country-borders',type:'line',source:'countries',paint:{'line-color':'#768973','line-opacity':['interpolate',['linear'],['zoom'],2,.5,8,.18],'line-width':.6}});
    map.addSource('country-locators',{type:'geojson',data:locatorData()});map.addLayer({id:'country-locators',type:'circle',source:'country-locators',maxzoom:7,paint:{'circle-color':colorExpression(),'circle-radius':4,'circle-stroke-color':'#fff','circle-stroke-width':1}});
    const pattern=new Uint8Array(8*8*4);for(let y=0;y<8;y++)for(let x=0;x<8;x++)if((x+y)%8<2){const p=(y*8+x)*4;pattern[p]=117;pattern[p+1]=125;pattern[p+2]=130;pattern[p+3]=120;}map.addImage('unknown-hatch',{width:8,height:8,data:pattern});
    map.addSource('hazard-raster',{type:'raster',tiles:[`${location.origin}/tiles/hazard/{z}/{x}/{y}.png`],tileSize:256,minzoom:7,maxzoom:10});map.addLayer({id:'hazard-raster',type:'raster',source:'hazard-raster',minzoom:7,paint:{'raster-resampling':'nearest','raster-fade-duration':0,'raster-opacity':.8}});
    map.addSource('hazard-cells',{type:'geojson',data:empty()});map.addLayer({id:'hazard-fill',type:'fill',source:'hazard-cells',minzoom:10,paint:{'fill-color':classColors,'fill-opacity':.10}});map.addLayer({id:'hazard-unknown',type:'fill',source:'hazard-cells',minzoom:10,filter:['==',['get','c'],4],paint:{'fill-pattern':'unknown-hatch','fill-opacity':.65}});map.addLayer({id:'hazard-outline',type:'line',source:'hazard-cells',minzoom:10,paint:{'line-color':'#6d7c69','line-width':.7,'line-opacity':.35}});
    map.addSource('buildings',{type:'vector',url:`pmtiles://${data.tile_url}`,maxzoom:14});map.addLayer({id:'building-fill',type:'fill',source:'buildings','source-layer':'building',minzoom:10,paint:{'fill-color':'#71877b','fill-opacity':['interpolate',['linear'],['zoom'],10,.12,15,.28]}});map.addLayer({id:'building-line',type:'line',source:'buildings','source-layer':'building',minzoom:14,paint:{'line-color':'#5e7067','line-width':.55,'line-opacity':.6}});
    map.addSource('points',{type:'geojson',data:empty(),maxzoom:19,tolerance:0});map.addLayer({id:'points',type:'circle',source:'points',minzoom:9,paint:{'circle-color':classColors,'circle-radius':['interpolate',['linear'],['zoom'],9,.7,13,2.2,17,4,22,6],'circle-opacity':.95,'circle-stroke-width':['interpolate',['linear'],['zoom'],9,0,15,.3],'circle-stroke-color':'#fff'}});
    map.addSource('selected-cell',{type:'geojson',data:empty()});map.addLayer({id:'selected-cell',type:'line',source:'selected-cell',paint:{'line-color':'#365944','line-width':2,'line-dasharray':[4,2]}});
    map.addSource('selected-point',{type:'geojson',data:empty()});map.addLayer({id:'selected-point',type:'circle',source:'selected-point',paint:{'circle-radius':8,'circle-color':'#fff','circle-opacity':.05,'circle-stroke-color':'#284b37','circle-stroke-width':2}});
    mapReady=true;controls.forEach(control=>control.disabled=false);updateSummary();updateLayers();updateLegend();cameraInfo();scheduleOriginals();saveView();document.body.dataset.ready='true';
  }catch(error){status(`Atlas initialization failed: ${error.message}`);console.error(error);}
});
map.on('moveend',()=>{if(!mapReady)return;updateNativeCells();updatePoints();updateLegend();cameraInfo();scheduleOriginals();saveView();});
map.on('mousemove',event=>{if(!mapReady)return;const layers=map.getZoom()<7?['country-fill','country-locators']:['points','building-fill'];map.getCanvas().style.cursor=map.queryRenderedFeatures(event.point,{layers}).length?'pointer':'';});
map.on('click',async event=>{
  if(!mapReady)return;
  if(map.getZoom()<7){const hit=map.queryRenderedFeatures(event.point,{layers:['country-fill','country-locators']})[0];if(byCountry.has(hit?.properties.id)){selectCountry(hit.properties.id);return;}}
  const point=map.queryRenderedFeatures([[event.point.x-6,event.point.y-6],[event.point.x+6,event.point.y+6]],{layers:['points']})[0];if(point){inspectFeature(point);return;}
  const building=map.queryRenderedFeatures(event.point,{layers:['building-fill']})[0];
  if(building?.properties.id&&state.layers.points){const id=building.properties.id;inspection++;$('inspector-title').textContent='Building footprint · checking original point';$('inspector-body').innerHTML=`<div class="record-id">${esc(id)}</div><div>Reading the original full polygon to locate its calculation point.</div>`;const x=event.lngLat.lng,y=event.lngLat.lat;requestOriginals([x-.002,y-.002,x+.002,y+.002],id);return;}
  const seq=++inspection,x=event.lngLat.lng,y=event.lngLat.lat;
  try{const [value]=await classify([[x,y]]);if(seq===inspection)recordDisplay({x,y,...value,kind:'hazard-cell',release:data.release});}catch(error){status(`Source cell unavailable: ${error.message}`);}
});
map.on('error',event=>{const message=event.error?.message||String(event.error||'');if(message.includes('pmtiles')||message.includes('overturemaps-extras'))status('External footprint previews unavailable. Original GeoParquet points can still be requested.');else if(message)console.warn('Map:',message);});
data.countries.slice().sort((a,b)=>name(a).localeCompare(name(b),'en')).forEach(c=>{const option=document.createElement('option');option.value=c.iso3;option.textContent=`${name(c)} · ${c.iso3}`;$('country-select').append(option);});
$('country-select').addEventListener('change',()=>selectCountry($('country-select').value));
$('city-select').addEventListener('change',()=>{const index=$('city-select').value;if(index==='')return;const city=data.cities[Number(index)];selectCountry(city.country,false);$('city-select').value=index;map.easeTo({center:city.point,zoom:16.6,duration:reduced?0:1000});});
for(const [id,key] of [['hazard-select','hazard'],['metric-select','metric']])$(id).addEventListener('change',()=>{state[key]=$(id).value;if(key==='hazard')state.pointClass=state.hazard==='medium_high'?-2:data.classes.indexOf(state.hazard);refreshExposure();});
for(const key of Object.keys(state.layers))$('layer-'+key).addEventListener('change',()=>{state.layers[key]=$('layer-'+key).checked;updateLayers();scheduleOriginals();saveView();});
$('world-button').addEventListener('click',()=>selectCountry('WORLD'));$('sgp-button').addEventListener('click',()=>selectCountry('SGP'));
$('present-button').addEventListener('click',()=>{const enabled=$('atlas').classList.toggle('presentation');$('present-button').setAttribute('aria-pressed',String(enabled));$('present-button').textContent=enabled?'Exit presentation':'Present';map.resize();});
$('panel-button').addEventListener('click',()=>{const hidden=$('atlas').classList.toggle('panel-hidden');$('panel-button').setAttribute('aria-expanded',String(!hidden));map.resize();});
$('fullscreen-button').addEventListener('click',async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await $('atlas').requestFullscreen();}catch{toast('Use your browser full-screen shortcut. Presentation mode is enabled.');$('atlas').classList.add('presentation');map.resize();}});
document.addEventListener('fullscreenchange',()=>{map.resize();$('fullscreen-button').textContent=document.fullscreenElement?'Exit full screen':'Full screen';});
$('share-button').addEventListener('click',async()=>{saveView();try{await navigator.clipboard.writeText(location.href);toast('View link copied. This local atlas must be running on the same computer.');}catch{toast('The view is saved in the address bar; copy its URL.');}});
$('save-map-button').addEventListener('click',()=>{
  try{
    const source=map.getCanvas(),canvas=document.createElement('canvas'),width=$('atlas').clientWidth,height=$('atlas').clientHeight;
    canvas.width=width;canvas.height=height;const ctx=canvas.getContext('2d'),record=active();
    ctx.fillStyle='#edf1ed';ctx.fillRect(0,0,width,height);ctx.drawImage(source,0,68,width,width*source.height/source.width);
    ctx.fillStyle='#fbfcf9';ctx.fillRect(0,0,width,68);ctx.fillRect(0,height-34,width,34);
    ctx.fillStyle='#23342f';ctx.font='600 21px sans-serif';ctx.fillText('Building Landslide Atlas',26,30);
    ctx.fillStyle='#718379';ctx.font='11px sans-serif';ctx.fillText(`World Bank / Arup 2020 · Overture ${data.release} · Research edition`,26,51);
    ctx.fillStyle='#fbfcf9f5';ctx.fillRect(20,90,326,328);
    ctx.fillStyle='#38533f';ctx.font='500 18px sans-serif';ctx.fillText(state.country==='WORLD'?'Global':name(record),40,122);
    ctx.font='11px sans-serif';ctx.fillText(`${classNames[state.hazard]} · ${state.metric==='share'?'share of mapped buildings':'mapped-building count'}`,40,148);
    ctx.font='40px sans-serif';ctx.fillText(state.metric==='share'?percent(selectedCount(record),record.total):number.format(selectedCount(record)),40,198);
    ctx.font='11px sans-serif';ctx.fillStyle='#718379';ctx.fillText(`${number.format(selectedCount(record))} of ${number.format(record.total)} mapped buildings`,40,224);
    ctx.fillText(`Hazard coverage ${percent(record.assessed,record.total)} · Unknown included`,40,244);
    labels.forEach((label,i)=>{const y=272+i*25;ctx.fillStyle=colors[i];ctx.fillRect(40,y-8,8,8);ctx.fillStyle='#63766a';ctx.fillText(label,56,y);ctx.textAlign='right';ctx.fillStyle='#344e3b';ctx.fillText(number.format(record.counts[data.classes[i]]),323,y);ctx.textAlign='left';});
    ctx.fillStyle='#fbfcf9ed';ctx.fillRect(376,height-111,width-414,60);ctx.fillStyle='#405c45';ctx.font='11px sans-serif';
    if(map.getZoom()<7){
      ctx.fillText(`${classNames[state.hazard]} · ${state.metric==='share'?'share of mapped buildings':'building count (log scale)'}`,392,height-91);
      const gradient=ctx.createLinearGradient(392,0,602,0);['#f3eddf','#e6c68c','#dca454','#c77c3e','#aa4c30'].forEach((color,i)=>gradient.addColorStop(i/4,color));ctx.fillStyle=gradient;ctx.fillRect(392,height-81,210,6);ctx.fillStyle='#63766a';ctx.fillText(state.metric==='share'?'0%                         50%                       100%':'0                          100k                         1B+',392,height-61);
    }else{
      ctx.fillText('Original landslide classes · native ~1 km cells and building points',392,height-91);
      const step=(width-446)/5;labels.forEach((label,i)=>{ctx.fillStyle=colors[i];ctx.fillRect(392+i*step,height-78,8,8);ctx.fillStyle='#63766a';ctx.fillText(label+(i===4?' / 255':''),407+i*step,height-70);});
    }
    ctx.fillStyle='#748774';ctx.font='10px sans-serif';ctx.fillText('Mapped exposure · scientific review pending · © OpenStreetMap / OpenFreeMap · © Overture · World Bank / Arup',22,height-12);ctx.textAlign='right';ctx.fillText($('coordinates').textContent,width-22,height-12);
    const filename=`landslide-${state.country}-${state.hazard}.png`;
    canvas.toBlob(blob=>{if(!blob){toast('Map export did not produce an image.');return;}const link=document.createElement('a'),url=URL.createObjectURL(blob);link.download=filename;link.href=url;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);},'image/png');
  }catch(error){toast(`Map export unavailable: ${error.message}`);}
});
$('methods-button').addEventListener('click',()=>$('methods-dialog').showModal());$('close-methods').addEventListener('click',()=>$('methods-dialog').close());$('clear-selection').addEventListener('click',clearSelection);
$('export-record').addEventListener('click',()=>{if(!selectedRecord)return;const record={...selectedRecord,hazard_class:data.classes[selectedRecord.c],source_model:'World Bank / Arup combined landslide hazard; 26 June 2020',hazard_source_sha256:data.hazard_source_sha256,source_data_commit:data.data_commit,point_method:selectedRecord.id?'Point on complete unclipped polygon surface':null,qualification:'Local point inspection; not a recomputation of national totals. Original source NoData 255 is unknown. Scientific accuracy remains unvalidated.'};const link=document.createElement('a'),url=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:'application/json'}));link.href=url;link.download=`landslide-${record.id||record.cell}.json`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&$('atlas').classList.contains('presentation')){$('atlas').classList.remove('presentation');$('present-button').setAttribute('aria-pressed','false');$('present-button').textContent='Present';map.resize();}});
if(innerWidth<=760){$('atlas').classList.add('panel-hidden');$('panel-button').setAttribute('aria-expanded','false');}
updateSummary();coreReady.catch(error=>{status(error.message);console.error(error);});
