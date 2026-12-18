// Read directories in batches. Chromium may return as few as 100 children per call.
async function collect(entry, path, output) {
  if (entry.name.startsWith('.') || entry.name==='Thumbs.db') return;
  if (entry.isFile) {
    const file = await new Promise((resolve,reject)=>entry.file(resolve,reject));
    if (/\.(glb|fbx|png|jpe?g|webp|svg|mp4|webm|tscn|tres|gdshader|gdshaderinc|mp3|ogg|flac|m4a|wav)$/i.test(file.name)) output.push({path:path+file.name,file});
    return;
  }
  const reader=entry.createReader();
  for (;;) {
    const chunk=await new Promise((resolve,reject)=>reader.readEntries(resolve,reject));
    if (!chunk.length) break;
    for (const child of chunk) await collect(child,path+entry.name+'/',output);
  }
}

export async function dropItems(transfer) {
  // Obtain handles synchronously before the browser closes the drag data store.
  const entries=[...transfer.items].map(item=>item.webkitGetAsEntry?.());
  const loose=[...transfer.files];
  if (!entries.some(entry=>entry?.isDirectory)) return loose;
  const output=[];
  for (const entry of entries) if (entry) await collect(entry,'',output);
  if (!output.length) throw Error('This folder contains no supported files.');
  if (entries.length===1) {
    for (const part of output) part.path=part.path.slice(entries[0].name.length+1);
  }
  return [bundle(entries.length===1 ? entries[0].name : packageName(output),output)];
}

function packageName(parts) {
  const first = parts.find(p=>/\.fbx$/i.test(p.file.name)) || parts[0];
  return first.file.name.replace(/\.[^.]+$/,'');
}

export function directoryItems(files) {
  const parts=[...files].filter(file=>/\.(glb|fbx|png|jpe?g|webp|svg|mp4|webm|tscn|tres|gdshader|gdshaderinc|mp3|ogg|flac|m4a|wav)$/i.test(file.name)).map(file=>({file,path:file.webkitRelativePath.split('/').slice(1).join('/')}));
  return parts.length ? [bundle(parts[0].file.webkitRelativePath.split('/')[0],parts)] : [];
}

function bundle(name, parts) {
  const header=new TextEncoder().encode(JSON.stringify(parts.map(({path,file})=>({path,size:file.size}))));
  const prefix=new DataView(new ArrayBuffer(4));
  prefix.setUint32(0,header.byteLength,true);
  return {name,parts,body:new Blob([prefix,header,...parts.map(p=>p.file)])};
}
