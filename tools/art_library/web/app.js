import {createElement, ArrowLeft, Box, Music, Film, ChevronRight, Copy, FileSearch, Folder, FolderOpen, FolderPlus, Image,
        Layers, LayoutGrid, List, Maximize2, Minus, PanelLeft, Plus, RefreshCw,
        RotateCcw, Search, Upload} from 'lucide';
import {createViewer, clearTiles, modelTile} from './models.js';
import {directoryItems,dropItems} from './drop.js';
import {publisher} from './publish.js';
import {previews,transfer,mediaPath as url} from './downloads.js';
import {sharing,fillFolders,getLibrary} from './share.js';
import {importEditor} from './edit.js';
import {fileActions} from './actions.js';

const $ = selector => document.querySelector(selector);
const icons = {ArrowLeft, ChevronRight, FileSearch, FolderOpen, FolderPlus, Layers, LayoutGrid, List, Maximize2, Minus,
               PanelLeft, Plus, RefreshCw, RotateCcw, Search, Upload};
function icon(symbol, cls) {
  const el = createElement(symbol);
  el.setAttribute('aria-hidden','true');
  if (cls) el.classList.add(cls);
  return el;
}
for (const el of document.querySelectorAll('[data-icon]')) el.replaceWith(icon(icons[el.dataset.icon]));
function tag(type, cls, text) {
  const el = document.createElement(type);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}
function button(cls, label, action) {
  const el = tag('button',cls);
  el.type = 'button';
  el.title = label;
  el.setAttribute('aria-label',label);
  el.onclick = action;
  return el;
}
const press = (el, on) => el.setAttribute('aria-pressed',String(on));
const fileSize = n => n > 1048576 ? (n / 1048576).toFixed(1)+' MB' : Math.ceil(n/1024)+' KB';
const count = (n, name) => n.toLocaleString()+' '+name+(n===1?'':'s');
let toastTimer;
function toast(text) {
  const el = $('#notice');
  el.textContent = text;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(()=>{el.hidden=true},4000);
}

let library,lookup,selected,visibleRows,viewer,mediaURL,activeId;
let category='',peer=false,layout='grid',loading=false,sequence=0;
let expandedCategories=new Set();
const locations=new Map();
const files = $('#files'), search = $('#search'), full = $('#full'), stage = $('#stage');
const img = $('#art'), canvas = $('#model'), placeholder = $('#placeholder');
let download, selection=0;
let zoom=1, tx=0, ty=0, drag, temporary, previewKey;
function transform() {
  img.style.transform = 'translate('+tx+'px,'+ty+'px) scale('+zoom+')';
  $('#fit').textContent = zoom===1 ? 'Fit' : Math.round(zoom*100)+'%';
}
function reset() {
  zoom=1; tx=ty=0; transform();
  if (!canvas.hidden) viewer?.reset();
}
function scaleBy(factor, x=0, y=0) {
  const prev = zoom;
  zoom = Math.max(1, Math.min(12, zoom*factor));
  tx = zoom===1 ? 0 : x-(x-tx)*zoom/prev;
  ty = zoom===1 ? 0 : y-(y-ty)*zoom/prev;
  transform();
}
img.onwheel = e => {
  e.preventDefault();
  const box = img.parentElement.getBoundingClientRect();
  scaleBy(Math.exp(-e.deltaY*.0016), e.clientX-box.x-box.width/2, e.clientY-box.y-box.height/2);
};
img.onpointerdown = e => {
  drag = [e.clientX-tx,e.clientY-ty];
  img.setPointerCapture(e.pointerId);
};
img.onpointermove = e => {
  if (!drag || zoom===1) return;
  tx = e.clientX-drag[0]; ty = e.clientY-drag[1];
  transform();
};
img.onlostpointercapture = ()=>{drag=null};
img.ondblclick = ()=> zoom===1 ? scaleBy(2) : reset();
$('#reset').onclick = $('#fit').onclick = reset;
$('#more').onclick = ()=>scaleBy(1.3);
$('#less').onclick = ()=>scaleBy(1/1.3);

async function present(row) {
  const key = row ? row.route+row.id+row.version : '';
  if(previewKey===key) {
    if(!row)placeholder.textContent=peer?'Select an asset to preview':'Select a local asset to preview';
    return;
  }
  const request=++selection;
  previewKey = key;
  download?.cancel();download?.finish();download=null;
  let inflight;
  const model = ['GLB','FBX'].includes(row?.format);
  viewer?.clear();
  if(mediaURL) {URL.revokeObjectURL(mediaURL);mediaURL=null}
  img.onload=img.onerror=null;img.removeAttribute('src');
  const player=$('#player');
  for (const old of player.children) {
    old.onerror=null;old.onloadeddata=null;old.pause();old.removeAttribute('src');old.load();
  }
  player.replaceChildren();player.hidden=true;
  canvas.hidden = img.hidden = true;
  placeholder.hidden = false;
  $('.viewActions').hidden = !row || !!row.error;
  $('#zoom').hidden = !row || model || !!row.error;
  if (!row || row.error) {
    placeholder.textContent = row?.error || (peer ? 'Select an asset to preview' : 'Select an asset to preview');
    return;
  }
  reset();
  $('#expandedHeading strong').textContent = row.name;
  placeholder.textContent = 'Loading preview…';
  function fail(message) {
    if (request!==selection) return;
    inflight?.finish();
    placeholder.hidden = false; placeholder.textContent = message;
    if(row.remote) {
      const retry=button('secondary','Retry',()=>{previewKey=null;present(row)});
      retry.append('Retry');
      placeholder.append(retry);
    }
    $('.viewActions').hidden = $('#zoom').hidden = true;
    canvas.hidden = img.hidden = true;
  }
  if (row.remote) {
    try {
      placeholder.hidden=true;
      download=inflight=transfer($('#previewDownload'),library.token);
      const blob=await previews.get(row,inflight);
      if (request!==selection) return;
      const query=new URLSearchParams({tab:library.tab,scope:library.scope,id:row.id,v:row.version});
      const response=await fetch('/api/details?'+query,{cache:'no-store'});
      const meta=await response.json();
      if (request!==selection) return;
      if (!response.ok) throw Error(meta.error);
      Object.assign(row,meta);
      for(const map of row.maps||[])map.route=row.route;
      if(!temporary && model) {
        // External textures become part of the model once we know its bindings.
        const attached=new Set(row.maps.filter(m=>m.id).map(m=>m.id));
        library.items=library.items.filter(item=>!attached.has(item.id));
        draw();
      } else if(!temporary)details(row);
      if(!model) {
        mediaURL=URL.createObjectURL(blob.asBlob());
        inflight.finish();placeholder.hidden=false;
      }
    } catch(err) {return fail(err.message)}
  }
  if (row.playback) {
    const media=tag(row.playback);
    media.controls=true;media.preload='metadata';media.loop=row.playback==='video';
    media.onloadedmetadata=()=>{if (request===selection) placeholder.hidden=true};
    media.onerror=()=>{player.hidden=true;fail('This clip cannot play in this browser. Check the file and codec.')};
    media.src=mediaURL||url(row);
    $('#zoom').hidden=$('#reset').hidden=true;
    player.hidden=false;player.append(media);return;
  }
  $('#reset').hidden=false;
  if (model) {
    canvas.hidden = false;
    try {
      viewer ||= createViewer(canvas);
      await viewer.show(row,$('#transport'),inflight);
      inflight?.finish();
      if(request===selection) {placeholder.hidden=true;modelTools()}
    } catch(err) {
      fail(viewer?(err.message||'This model could not be previewed.'):'3D previews require WebGL 2. Check browser graphics acceleration.');
    }
  } else {
    img.alt = row.name;
    img.onload = ()=>{if (key===previewKey) placeholder.hidden=true};
    img.onerror = ()=>fail('This image could not be opened.');
    img.hidden = false;
    img.src = mediaURL||url(row);
  }
}
function expand(row) {
  if (!row || row.error || full.open) return;
  if (row.id !== selected?.id) temporary = row;
  full.append(stage);
  full.showModal();
  present(row);
  $('#back').focus();
}
$('#expand').onclick = ()=>expand(selected);
$('#back').onclick = ()=>full.close();
full.onclose = ()=>{
  $('#inspector').prepend(stage);
  if (temporary) {
    temporary = null;
    present(selected);
  }
  viewer?.draw();
};

function modelTools() {
  const container=$('#modelTools'),info=viewer?.info();
  if(!container || !info || temporary) return;
  container.replaceChildren();
  if(info.names.length>1) {
    const picker=tag('select');
    picker.setAttribute('aria-label','Inspect model or part');
    picker.add(new Option('Full model','whole'));
    if(info.base)picker.add(new Option('Base model','base'));
    const group=tag('optgroup');
    group.label='Individual parts';
    info.names.forEach((name,i)=>{
      const plain=name.replace(/^Style_/i,'').replace(/_/g,' ').replace(/(\D)(\d+)$/,'$1 $2');
      const option=new Option(plain[0].toUpperCase()+plain.slice(1),String(i));
      option.title=name;
      group.append(option);
    });
    picker.append(group);picker.value=info.choice;
    const update=()=>{
      const label=picker.selectedOptions[0].text;
      const isolated=!['whole','base'].includes(picker.value);
      const note=$('#partNote');
      note.hidden=!isolated;
      note.textContent=isolated?label+' · Geometry only'+(rowEye(label)?' · Godot draws the irises and pupils.':''):'';
      const copy=$('#copyModel');
      if(copy) {
        copy.textContent=isolated?'Copy whole model':'Copy to library';
        copy.title=copy.textContent;
        copy.setAttribute('aria-label',copy.textContent);
      }
    };
    const rowEye=label=>label.toLowerCase().includes('eyes') && selected?.finish?.includes('Godot');
    picker.onchange=()=>{picker.value=viewer.focus(picker.value);update()};
    update();
    container.append(tag('strong','','Parts · '+info.names.length),picker);
  }
  if(!info.clips)container.append(tag('span','muted','No embedded animations'));
}

function details(row) {
  const detail = $('#details');
  detail.replaceChildren();
  if (!row) return;
  const title = tag('div','titleline');
  title.append(tag('h3','',row.name),tag('span','type',row.format));
  if(row.primary)title.append(tag('span','primaryAsset','Main model'));
  const facts = tag('div','facts');
  const stats = [fileSize(row.size)];
  if (row.width) stats.push(row.width+' × '+row.height);
  if (row.triangles!=null) stats.push(count(row.triangles,'triangle'),row.materials ? count(row.materials,'material') : 'No embedded materials',count(row.textures,'texture'));
  else if (row.format==='FBX' && row.textures!=null) stats.push(count(row.textures,'external texture'));
  if (row.clips) stats.push(count(row.clips,'animation'));
  stats.forEach(s=>facts.append(tag('span','',s)));
  const location = tag('div','where');
  const path = library.prefix+row.path;
  const copy = button('icon','Copy project path',async()=>{
    try {await navigator.clipboard.writeText((library.project?'res://':'')+path); toast('Project path copied')}
    catch {toast('Select the file path to copy it.')}
  });
  copy.append(icon(Copy));
  const label=tag('span','',path);
  label.title=path;
  location.append(icon(Folder),label);
  if (!peer) location.append(copy);
  const note=tag('p','partNote');note.id='partNote';note.hidden=true;
  detail.append(note,title,facts,location);
  if (!peer) actions.details(detail,row);
  shares.addCopy(detail,row);
  if(row.effect) {
    const src=tag('details','maps');
    src.append(tag('summary','',row.sources.length?count(row.sources.length,'source file'):'Recording only'));
    for(const f of row.sources)src.append(tag('p','muted',f));
    detail.append(src);
  }
  if(['GLB','FBX'].includes(row.format)){
    const parts=tag('div','modelTools');parts.id='modelTools';
    detail.append(parts);
    modelTools();
  }
  if (row.finish) detail.append(tag('p','explain',row.finish));
  if (row.missing?.length) detail.append(tag('p','error',(row.effect?'Check effect files · ':'Missing or ambiguous images · ')+row.missing.join(', ')));
  if (row.maps?.length) {
    const maps=tag('details','maps');
    maps.append(tag('summary','',row.maps.some(m=>m.id&&!m.extracted)?'Texture files':'Embedded textures'));
    for (const map of row.maps) {
      const line=tag('div','where');
      if (map.id && !peer) {
        const thumb=tag('img');
        thumb.loading='lazy'; thumb.alt=''; thumb.src=url(map,true);
        line.append(thumb);
      }
      const name=tag('span','clip',map.name);
      name.title=map.extracted?'Embedded and extracted by Godot':map.name;
      line.append(tag('strong','',map.role),name);
      maps.append(line);
    }
    detail.append(maps);
  }
  const links = row.refs.map(id=>lookup.get(id)).filter(Boolean);
  if (links.length && !peer) {
    const top = tag('div','linksTop');
    top.append(tag('strong','','Linked artwork'), tag('span','muted',String(links.length)));
    const strip = tag('div','references');
    for (const ref of links) {
      const b = button('ref','View '+ref.name,()=>expand(ref));
      const thumb = tag('img');
      thumb.alt = ''; thumb.src = url(ref,true); thumb.loading='lazy';
      b.append(thumb,tag('span','clip',ref.name));
      strip.append(b);
    }
    detail.append(top,strip);
  }
}

function select(row) {
  selected = row;
  activeId = row?.id;
  for (const tile of document.querySelectorAll('.tile')) press(tile,tile.dataset.id===activeId);
  if (!temporary) present(row);
  details(row);
}

// Browser-native lazy images can fetch several screens ahead. Limit GitHub
// requests to visible cards, sharing the same bounded cache as full previews.
let thumbnailsInFlight=0;
const visibleThumbs=new Set();
const remoteImages=new IntersectionObserver(entries=>{
  for(const entry of entries) {
    if(entry.isIntersecting)visibleThumbs.add(entry.target);
    else visibleThumbs.delete(entry.target);
  }
  loadVisible();
});
function loadVisible() {
  while(visibleThumbs.size && thumbnailsInFlight<3) {
    const picture=visibleThumbs.values().next().value;
    visibleThumbs.delete(picture);
    remoteImages.unobserve(picture);
    if(!picture.isConnected)continue;
    thumbnailsInFlight++;
    showThumbnail(picture).finally(()=>{thumbnailsInFlight--;loadVisible()});
  }
}
async function showThumbnail(picture) {
  let source;
  try {
    const file=await previews.get(picture.item,null,true);
    if(!picture.isConnected)return;
    source=URL.createObjectURL(file.asBlob());
    picture.src=source;
    await picture.decode();
  } catch {picture.classList.add('failed')}
  finally {if(source)URL.revokeObjectURL(source)}
}
function tile(row) {
  const el = button('tile',row.name+' · '+row.path,()=>select(row));
  el.dataset.id = row.id;
  el.ondblclick = ()=>expand(row);
  const model = ['GLB','FBX'].includes(row.format);
  const holder = tag('span',model?'holder':'holder picture');
  holder.append(icon(model?Box:row.playback==='audio'?Music:row.playback?Film:Image));
  if (!row.error && (peer ? row.thumb : !row.playback)) {
    const picture=tag('img');
    picture.alt='';
    if (peer) {picture.item=row;remoteImages.observe(picture)}
    else if (model) modelTile(picture,row);
    else {
      picture.loading='lazy'; picture.src=url(row,true);
      picture.onerror=()=>picture.classList.add('failed');
    }
    holder.append(picture);
  }
  const body=tag('span','text');
  const summary=row.error?'Check file':model&&row.textures!=null?count(row.textures,'texture'):row.width?row.width+' × '+row.height:fileSize(row.size);
  body.append(tag('strong','',row.name),tag('small','',row.format+' · '+summary));
  if(row.primary)holder.append(tag('span','primaryAsset','Main model'));
  el.append(holder,body);
  if (!peer) actions.mark(el,row);
  return el;
}

function expandPath(path) {
  const parts=path.split('/');
  for(let i=1;i<=parts.length;i++)expandedCategories.add(parts.slice(0,i).join('/'));
}
function changeFolder(path) {
  category=path;expandPath(path);
  search.value='';activeId=null;
  $('.folders').classList.remove('open');
  draw(true);
}

function folders() {
  const nav=$('nav'), offset=nav.parentElement.scrollTop;
  nav.replaceChildren();
  if(library.empty)return;
  const counts=new Map(),children=new Map();
  for(const path of library.folders) {
    if(!path)continue;
    const parent=path.split('/').slice(0,-1).join('/');
    if(!children.has(parent))children.set(parent,[]);
    children.get(parent).push(path);
  }
  for(const row of library.items) {
    const keys=row.category.split('/');
    for(let i=0;i<=keys.length;i++) {
      const path=keys.slice(0,i).join('/');
      if(i && !path)continue;
      counts.set(path,(counts.get(path)||0)+1);
    }
  }
  function entry(path,depth) {
    const nested=children.get(path);
    const expanded=!path||expandedCategories.has(path);
    const name=path?path.split('/').pop():library.label;
    const line=tag('div','folderLine');
    line.style.paddingLeft=Math.min(5,depth)*9+'px';
    const b=button('',name,()=>changeFolder(path));
    b.dataset.category=path;
    b.title=path||library.directory||'Repository root';
    b.setAttribute('aria-current',String(category===path&&!search.value));
    b.append(icon(path===category?FolderOpen:Folder),tag('span','clip',name));
    if(counts.get(path))b.append(tag('small','',String(counts.get(path))));
    if(nested && path) {
      const caret=button('caret',(expanded?'Collapse ':'Expand ')+name,()=>{
        if(expanded) expandedCategories.delete(path);
        else expandedCategories.add(path);
        folders();
        [...nav.querySelectorAll('[data-category]')].find(n=>n.dataset.category===path)
          ?.previousElementSibling?.focus({preventScroll:true});
      });
      caret.append(icon(ChevronRight));
      caret.setAttribute('aria-expanded',String(expanded));
      line.append(caret);
    } else line.classList.add(path?'leaf':'root');
    line.append(b);nav.append(line);
    if(nested&&expanded) for(const kid of nested)entry(kid,depth+1);
  }
  entry('',0);
  nav.parentElement.scrollTop=offset;
}
function draw(resetScroll=false) {
  if (!library) return;
  $('main').hidden=!!library.empty;
  $('#welcome').hidden=!library.empty;
  $('.bar').classList.toggle('welcomeBar',!!library.empty);
  if(library.empty)$('#startChoices').replaceChildren(shares.choices());
  const readonly=peer||library.empty;
  $('#newFolder').hidden=$('#import').hidden=!!readonly;
  $('#scan').hidden=!library.project;
  search.disabled=!!library.empty;
  shares.tabs(library);
  search.placeholder=peer?'Search repository':'Search library';
  const q=search.value.trim().toLowerCase();
  if(!library.folders.includes(category))category='';
  folders();
  visibleRows=library.items.filter(row=>q
    ? (row.name+' '+row.path+' '+row.format).toLowerCase().includes(q)
    : !category || row.category===category || row.category.startsWith(category+'/'));
  const activeIndex=activeId?visibleRows.findIndex(row=>row.id===activeId):-1;
  const head=$('#crumbs');
  head.textContent=q?'Search results':category.split('/').pop()||library.label;
  head.title=library.directory||library.prefix||'';
  if(!library.empty)head.append(tag('span','',String(visibleRows.length)));
  for (const b of document.querySelectorAll('[data-layout]')) press(b,b.dataset.layout===layout);
  const gallery=$('#gallery'), results=$('#results'), empty=$('#results .empty');
  const pos=results.scrollTop;
  clearTiles();remoteImages.disconnect();visibleThumbs.clear();
  gallery.className=layout;
  const batch=180;
  let shown=0;
  function nextBatch() {
    const rows=visibleRows.slice(shown,shown+batch);
    gallery.append(...rows.map(tile));
    shown+=rows.length;
    if(activeId) {
      const active=gallery.querySelector('[data-id="'+activeId+'"]');
      if(active)press(active,true);
    }
  }
  gallery.replaceChildren();
  do {nextBatch()} while(shown<visibleRows.length && (shown<=activeIndex || !resetScroll && results.scrollHeight<pos+results.clientHeight));
  results.onscroll=()=>{
    if(shown<visibleRows.length && results.scrollTop+results.clientHeight>results.scrollHeight-600)nextBatch();
  };
  results.scrollTop=resetScroll?0:pos;
  empty.hidden=!!visibleRows.length;
  if (!empty.hidden) {
    const message=q?'No matching assets':'This folder is empty';
    empty.replaceChildren(icon(q?Search:FolderOpen),tag('strong','',message));
    if(q) {
      const clear=button('secondary','Clear search',()=>{search.value='';draw(true)});
      clear.textContent='Clear search';empty.append(clear);
    } else if(!peer)empty.append('Drop a file or folder here.');
  }
  $('#dropHint').hidden=!!readonly||!!q;
  select(visibleRows[activeIndex] || (peer?undefined:visibleRows[0]));
}

async function post(path,query={},data='{}',headers={}) {
  const selectedTab=library;
  const response=await fetch('/api/'+path+'?'+new URLSearchParams({...query,
    tab:selectedTab.tab,scope:selectedTab.scope||''}),{
    method:'POST',headers:{...headers,'X-Local-Token':selectedTab.token},body:data});
  const result=await response.json();
  if (!response.ok) throw Error(result.error);
  return result;
}
function render(data,initial=false,saved=null,reveal=null) {
  if(data.empty)data={...data,tab:'',items:[],folders:[],label:'Art Library'};
  const changed=data.scope!==library?.scope;
  library=data;
  previews.resize(data.cacheMB||256);
  if(initial)refreshPreviews();
  if(changed)actions.reset();
  peer=!!data.remote;
  lookup=new Map();
  for(const row of data.items) {
    row.route=data.tab+'/'+data.scope+'/';
    for(const map of row.maps||[])map.route=row.route;
    lookup.set(row.id,row);
  }
  if(initial) {
    const main=data.items.find(r=>r.primary);
    category=reveal?.category??saved?.category??(main?main.category.split(/\/(?:Not )?Approved(?:\/|$)/i)[0]:'');
    expandedCategories=new Set(saved?.expanded||[]);
    expandPath(category);
    search.value=reveal?'':saved?.query||'';
    activeId=reveal?.id||saved?.activeId;
    previewKey=null;
  }
  if(data.project){actions.status();actions.run()}
  if(data.warning)toast(data.warning);
}
function remember() {
  if(!library?.tab)return;
  locations.set(library.tab,{category,activeId,query:search.value,expanded:[...expandedCategories],
    scroll:$('#results').scrollTop,nav:$('.folders').scrollTop});
}
async function openTab(tab,ready=false,reveal=null) {
  if(loading)return;
  const current=++sequence;
  remember();loading=true;
  $('.bar').classList.add('loading');
  $('main').inert=true;
  try {
    if(tab&&!ready)await post('select',{},JSON.stringify({tab}));
    const data=await getLibrary(tab,true);
    if(current!==sequence)return;
    const saved=locations.get(data.tab);
    render(data,true,saved,reveal);draw(true);
    $('.folders').scrollTop=saved?.nav||0;
    $('#results').scrollTop=reveal?0:saved?.scroll||0;
    if(reveal)$('#gallery .tile[aria-pressed=true]')?.scrollIntoView({block:'nearest'});
    else if(!saved)$('nav [aria-current=true]')?.scrollIntoView({block:'nearest'});
  } catch(err) {
    if(!tab)toast(err.message);
    else shares.unavailable(tab,err.message);
  } finally {
    loading=false;$('main').inert=false;$('.bar').classList.remove('loading');
  }
}
async function refresh(force=false,after) {
  if(loading||!library)return;
  const current=++sequence;
  try {
    const data=await getLibrary(library.tab,force,force?null:library.tag);
    if(!data||current!==sequence)return;
    render(data,library.empty&&!data.empty);
    if(after)after();
    else draw();
  } catch(err) {toast(err.message)}
}

const target=$('#target');
const editor=importEditor($,post);
$('#importDialog').onclose=()=>editor.clear();
let chosen=[];
function destination() {
  $('#destination').textContent=library.directory+' / '+target.value;
}
function listFiles(items) {
  chosen=[...items];
  $('#fileList').textContent=chosen.map(f=>f.parts ? f.name+' · '+count(f.parts.length,'file') : f.name).join(', ');
  $('#confirmImport').disabled=!chosen.length;
  editor.start(chosen);
}
function openImport(items=[],dest={category}) {
  if (!library || library.empty || peer || loading) return;
  files.value='';
  $('#directory').value='';
  $('#importForm .error').textContent='';
  fillFolders(target,library);
  target.value=dest.category;
  destination();
  listFiles(items);
  $('#importDialog').showModal();
}
target.onchange=destination;
files.onchange=()=>listFiles(files.files);
$('#directory').onchange=e=>listFiles(directoryItems(e.target.files));
$('#import').onclick=()=>openImport();
$('#newFolder').onclick=()=>{
  if (!library || library.empty || peer || loading) return;
  fillFolders($('#folderParent'),library);
  $('#folderParent').value=category;
  $('#folderName').value=''; $('#folderForm .error').textContent='';
  $('#folderDialog').showModal(); $('#folderName').focus();
};
for (const b of document.querySelectorAll('[data-cancel]')) b.onclick=()=>b.closest('dialog').close();
$('#folderForm').onsubmit=async e=>{
  e.preventDefault();
  const name=$('#folderName').value.trim();
  try {
    const result=await post('folder',{name,parent:$('#folderParent').value});
    $('#folderDialog').close();
    await refresh(true,()=>changeFolder(result.folder));
  } catch(err) {$('#folderForm .error').textContent=err.message}
};
let importing=false;
$('#importDialog').oncancel=e=>{if(importing)e.preventDefault()};
$('#importForm').onsubmit=async e=>{
  e.preventDefault();
  if (importing || peer || !chosen.length) return;
  importing=true;
  const dest=target.value, failures=[], failed=[], imported=[];
  const controls=$('#importForm').querySelectorAll('button,input,select');
  controls.forEach(el=>el.disabled=true);
  try {
    for (const file of editor.selection(chosen)) {
      try {
        const result=await post(file.parts?'package':'import',{category:dest,name:file.name},file.body||file);
        imported.push(result.id);
      } catch(err) {failures.push(file.name+' — '+err.message);failed.push(file)}
    }
    if (imported.length) {
      await refresh(true,()=>{
        expandedCategories.add(dest);
        category=dest;expandPath(dest);search.value='';activeId=imported[0];
        draw(true);
      });
    }
    if (failures.length) {
      if(failed.length!==chosen.length) listFiles(failed);
      $('#importForm .error').textContent=failures.join(' ');
    } else {
      $('#importDialog').close();
      toast('Imported '+count(imported.length,'file')+' into '+(dest||library.label));
    }
  } finally {
    importing=false;
    controls.forEach(el=>el.disabled=false);
  }
};
window.ondragover=e=>{
  e.preventDefault();
  if (e.dataTransfer.types.includes('application/x-library-tab'))return;
  if (library && !library.empty && !peer && !document.querySelector('dialog[open]')) $('.library').classList.add('drag');
};
window.ondragleave=e=>{if (!e.relatedTarget) $('.library').classList.remove('drag')};
window.ondrop=async e=>{
  e.preventDefault();
  $('.library').classList.remove('drag');
  if (e.dataTransfer.types.includes('application/x-library-tab') || document.querySelector('dialog[open]')) return;
  if (peer) return toast('Switch to a local library to import.');
  if(!library||library.empty||loading)return toast('Open a folder before importing.');
  const drop=e.target.closest('nav button[data-category]');
  const scope=library.scope;
  try {
    const items=await dropItems(e.dataTransfer);
    if(scope===library.scope)openImport(items,drop?.dataset);
  }
  catch(err) {toast(err.message)}
};
$('#drawer').onclick=()=>$('.folders').classList.toggle('open');
document.addEventListener('pointerdown',e=>{
  if (!e.target.closest('.folders,#drawer')) $('.folders').classList.remove('open');
});
search.oninput=()=>draw(true);
$('#refresh').onclick=()=>openTab(library.tab);
for (const b of document.querySelectorAll('[data-layout]')) b.onclick=()=>{layout=b.dataset.layout;draw(true)};
document.onkeydown=e=>{
  if (e.key==='Escape') $('.folders').classList.remove('open');
  if (document.querySelector('dialog[open]') || e.target===search) return;
  if (e.key==='/' && !e.ctrlKey && !e.altKey) {e.preventDefault();search.focus()}
  const focused=e.target.closest('.tile');
  if (e.key===' ' && focused) {
    e.preventDefault();
    select(lookup.get(focused.dataset.id));
    expand(selected);
  }
};
const refreshPreviews=publisher(()=>library,toast);
const shares=sharing({refreshPreviews,$,tag,button,post,toast,get:()=>library,open:openTab,updateTabs:tabs=>{library.tabs=tabs;shares.tabs(library)},settingsChanged:tab=>{
  previews.clear();locations.delete(tab);
}});
const actions=fileActions({$,tag,button,post,toast,snapshot:()=>library,redraw:()=>draw(),changed:result=>{
  return refresh(true,()=>{
    if(result.category!=null) {
      category=result.category;expandPath(category);search.value='';activeId=result.id;
    }
    draw();
  });
}});
window.addEventListener('resize',()=>{if(library)shares.tabs(library)});
async function start() {
  try {
    const data=await getLibrary('');
    render(data,true);draw();
    if(!data.empty)$('nav [aria-current=true]')?.scrollIntoView({block:'nearest'});
  } catch(err) {
    placeholder.textContent=err.message;
    $('#refresh').onclick=()=>location.reload();
  }
}
start();
setInterval(()=>{
  if(!document.hidden&&!peer&&!library?.empty&&!document.querySelector('dialog[open]'))refresh();
},3000);
// GitHub previews and open dialogs don't use the local folder refresh loop.
setInterval(()=>{
  if(!document.hidden&&(peer||library?.empty||document.querySelector('dialog[open]')))
    fetch('/api/identity',{cache:'no-store'}).catch(()=>{});
},60000);
