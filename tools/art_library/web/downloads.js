// Each tab owns its bytes. The current decoder and renderer have separate lifetimes.
export class PreviewCache {
  constructor(limit=256*1024*1024) {
    this.limit=limit;
    this.files=new Map();
    this.pending=new Map();
    this.bytes=0;
  }
  async get(row) {
    const key=mediaPath(row);
    if (this.files.has(key)) {
      const hit=this.files.get(key);
      this.files.delete(key);
      this.files.set(key,hit);
      return hit;
    }
    if (this.pending.has(key)) return this.pending.get(key);
    const job=(async()=>{
      const response=await fetch(key,{cache:'no-store'});
      if (!response.ok) throw Error((await response.json()).error || 'Preview unavailable. Refresh the repository.');
      const bytes=await response.arrayBuffer();
      const blob={bytes,type:response.headers.get('Content-Type'),size:bytes.byteLength,
        arrayBuffer:async()=>bytes.slice(0),asBlob:()=>new Blob([bytes],{type:blob.type})};
      if (this.pending.get(key)===job && blob.size<=this.limit) {
        while(this.bytes+blob.size>this.limit) {
          const oldest=this.files.keys().next().value;
          this.bytes-=this.files.get(oldest).size;
          this.files.delete(oldest);
        }
        this.files.set(key,blob);
        this.bytes+=blob.size;
      }
      return blob;
    })();
    this.pending.set(key,job);
    try {return await job}
    finally {if(this.pending.get(key)===job)this.pending.delete(key)}
  }
  clear() {this.pending.clear();this.files.clear();this.bytes=0}
}
export const previews=new PreviewCache();
globalThis.addEventListener?.('pagehide',()=>previews.clear());

export async function teamModel(row) {
  const file=await previews.get(row);
  const urls=[];
  try {
    const maps=[];
    for (const map of row.maps) {
      if (map.id && (row.format==='FBX'||map.role==='Base color')) {
        const url=URL.createObjectURL((await previews.get(map)).asBlob());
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
