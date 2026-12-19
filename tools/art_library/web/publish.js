import {sharedModelTile} from './models.js';
import {mediaPath} from './downloads.js';
import {beginWork,disconnected} from './lifetime.js';

async function render(row,output) {
  if (row.format==='GLB'||row.format==='FBX') {
    const data=await sharedModelTile(row,output);
    const bytes=Uint8Array.from(atob(data.split(',')[1]),s=>s.charCodeAt(0));
    return new Blob([bytes],{type:'image/webp'});
  }
  const response=await fetch(mediaPath(row,true),{cache:'no-store'});
  if(!response.ok)throw Error('Cannot read '+row.name);
  const blob=await response.blob();
  if(row.format!=='SVG')return blob;
  const url=URL.createObjectURL(blob);
  try {
    const img=new Image();
    img.src=url;
    await img.decode();
    const canvas=document.createElement('canvas');
    const factor=Math.min(420/img.naturalWidth,365/img.naturalHeight);
    canvas.width=Math.max(1,Math.round(img.naturalWidth*factor));
    canvas.height=Math.max(1,Math.round(img.naturalHeight*factor));
    canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);
    return await new Promise(resolve=>canvas.toBlob(resolve,'image/webp',.84));
  } finally {URL.revokeObjectURL(url)}
}

const status=new Map();
export const previewStatus=tab=>status.get(tab)||'Checking for changes…';

// Keep one renderer and at most one generated file in flight. Never select another tab.
export function publisher(get,toast) {
  let working=false,again=false;
  const enabled=tab=>!disconnected && get()?.tabs.some(t=>t.tab===tab && t.kind==='local' && t.sharedPreviews);
  async function send(tab,scope='',name='',body=null) {
    const params=new URLSearchParams({tab,scope,name});
    const response=await fetch((name?'/api/preview?':'/api/previews?')+params,{
      method:'POST',headers:{'X-Local-Token':get().token},body
    });
    const data=await response.json();
    if(!response.ok)throw Error(data.error);
    return data;
  }
  async function generate(tab) {
    const {scope,pending,total}=await send(tab);
    const finish=pending.length?beginWork():null;
    try {await renderBatch(tab,scope,pending,total)}
    finally {finish?.()}
  }
  async function renderBatch(tab,scope,pending,total) {
    const previous=status.get(tab);
    let done=total-pending.length, failed=0;
    for(const {row,output} of pending) {
      if(!enabled(tab))return;
      status.set(tab,'Generating '+(done+1)+' of '+total+' · '+row.name);
      row.route=tab+'/'+scope+'/';
      for(const map of row.maps||[])map.route=row.route;
      try {
        const image=await render(row,output);
        if(!enabled(tab))return;
        if(!image || image.type!=='image/webp')throw Error('WebP unavailable');
        await send(tab,scope,output,image);
      } catch(err) {
        if(!enabled(tab))return;
        failed++;
        console.warn('Shared thumbnail skipped',row.name,err.message);
      }
      done++;
      await new Promise(resolve=>setTimeout(resolve,20));
    }
    const text=failed?failed+' previews failed. Retrying shortly.':total+' shared thumbnails ready';
    if(pending.length&&enabled(tab)&&previous!==text)toast(text);
    status.set(tab,text);
  }
  async function run() {
    if(disconnected)return;
    if(working){again=true;return}
    working=true;
    try {
      for(const rec of get()?.tabs||[]) {
        if(!enabled(rec.tab)){status.delete(rec.tab);continue}
        try {await generate(rec.tab)}
        catch(err) {
          if(enabled(rec.tab)&&status.get(rec.tab)!==err.message)toast(err.message);
          status.set(rec.tab,err.message);
        }
      }
    } finally {
      working=false;
      if(again){again=false;setTimeout(run,500)}
    }
  }
  setInterval(()=>{if(!working)run()},20000);
  return run;
}
