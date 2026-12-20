// The budget covers downloaded bytes in this window. Decoders and GPU allocations are separate.
const MiB=1024*1024;
export function transfer(panel,token,options={}) {
  const label=document.createElement('span'), stop=document.createElement('button');
  const bar=document.createElement('progress');
  stop.type='button';stop.className='secondary';stop.textContent='Cancel download';
  panel.replaceChildren(label,bar,stop);
  panel.hidden=false;
  let cancelled=false,active=null;
  function cancel() {
    cancelled=true;
    stop.disabled=true;
    label.textContent='Cancelling…';
    active?.();
  }
  stop.onclick=cancel;
  async function run(row,task) {
    if(cancelled)throw Error('Download cancelled.');
    const id=crypto.randomUUID();
    let finished=false,busy=false;
    const name=row?.name||'files';
    label.textContent='Downloading '+name+'…';
    bar.removeAttribute('value');
    async function report() {
      if(finished||busy)return;
      busy=true;
      try {
        const resp=await fetch('/api/transfer?name='+id+(cancelled?'&cancel=1':''),{
          method:'POST',headers:{'X-Local-Token':token},cache:'no-store'});
        const data=await resp.json();
        if(finished||cancelled||data.received==null)return;
        if(data.finishing){stop.disabled=true;label.textContent=options.finishing||'Finishing copy…';return}
        label.textContent='Downloading '+name+' · '+(data.received/MiB).toFixed(1)+
          (row?.size?' of '+(row.size/MiB).toFixed(1):'')+' MB';
        if(row?.size){
          bar.max=row.size;bar.value=data.received;
          bar.setAttribute('aria-label',name+' download');
          options.progress?.(data.received,row.size);
        }
      } catch {} // The download itself reports failures.
      finally {busy=false}
    }
    active=report;
    const timer=setInterval(report,250);
    try {
      const result=await task({'X-Download-ID':id});
      if(cancelled && row)throw Error('Download cancelled.');
      return result;
    } finally {
      clearInterval(timer);finished=true;active=null;
    }
  }
  return {run,cancel,get cancelled(){return cancelled},finish(){
    if(label.parentNode===panel){panel.replaceChildren();panel.hidden=true}
  }};
}
export class PreviewCache {
  constructor(limit=256*1024*1024) {
    this.limit=limit;
    this.files=new Map();
    this.pending=new Map();
    this.bytes=0;
  }
  resize(mb) {
    if(![256,512,1024].includes(mb))throw Error('Unsupported cache size.');
    this.limit=mb*MiB;
    this.trim();
  }
  trim(incoming=0) {
    while(this.bytes+incoming>this.limit && this.files.size) {
      const oldest=this.files.keys().next().value;
      this.bytes-=this.files.get(oldest).size;
      this.files.delete(oldest);
    }
  }
  async get(row,control,small=false) {
    const key=mediaPath(row,small);
    if (this.files.has(key)) {
      const hit=this.files.get(key);
      this.files.delete(key);
      this.files.set(key,hit);
      return hit;
    }
    const active=this.pending.get(key);
    if(active&&!active.control?.cancelled){
      try{return await active}
      catch(error){
        // A pane that shared a texture can continue if its original owner cancelled.
        if(!active.control?.cancelled||control?.cancelled)throw error;
        return this.get(row,control,small);
      }
    }
    const read=async headers=>{
      const response=await fetch(key,{cache:'no-store',headers});
      if (!response.ok) throw Error((await response.json()).error || 'Preview unavailable. Refresh the repository.');
      return {bytes:await response.arrayBuffer(),type:response.headers.get('Content-Type')};
    };
    const job=(async()=>{
      const {bytes,type}=await (control?control.run(row,read):read({}));
      const blob={bytes,type,size:bytes.byteLength,
        arrayBuffer:async()=>bytes.slice(0),asBlob:()=>new Blob([bytes],{type:blob.type})};
      if (this.pending.get(key)===job && blob.size<=this.limit) {
        this.trim(blob.size);
        this.files.set(key,blob);
        this.bytes+=blob.size;
      }
      return blob;
    })();
    job.control=control;
    this.pending.set(key,job);
    try {return await job}
    finally {if(this.pending.get(key)===job)this.pending.delete(key)}
  }
  clear() {this.pending.clear();this.files.clear();this.bytes=0}
}
export const previews=new PreviewCache();
globalThis.addEventListener?.('pagehide',()=>previews.clear());

export async function remoteDetails(row,source,control) {
  // Reading the pinned blob first discovers its external map bindings.
  const blob=await previews.get(row,control);
  if(control.cancelled)throw Error('Download cancelled.');
  const query=new URLSearchParams({tab:source.tab,scope:source.scope,id:row.id,v:row.version});
  const response=await fetch('/api/details?'+query,{cache:'no-store'});
  const meta=await response.json();
  if(control.cancelled)throw Error('Download cancelled.');
  if(!response.ok)throw Error(meta.error);
  Object.assign(row,meta);
  for(const map of row.maps||[])map.route=row.route;
  return blob;
}

export async function teamModel(row,control,blob) {
  const file=blob||await previews.get(row,control);
  const urls=[];
  try {
    const maps=[];
    for (const map of row.maps) {
      if (map.id && (row.format==='FBX'||map.role==='Base color')) {
        const url=URL.createObjectURL((await previews.get(map,control)).asBlob());
        urls.push(url);
        maps.push({...map,url});
      } else maps.push(map);
    }
    return {row:{...row,file,maps},dispose:()=>urls.forEach(url=>URL.revokeObjectURL(url))};
  } catch(e) {
    urls.forEach(url=>URL.revokeObjectURL(url));
    throw e;
  }
}

export function mediaPath(row,small=false) {
  return (small?'/thumb/':'/media/')+(row.route||'')+row.id+'?v='+row.version;
}
