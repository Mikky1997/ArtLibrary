import {MeshStandardMaterial} from 'three';
import {GLTFExporter} from 'three/examples/jsm/exporters/GLTFExporter.js';
import {createViewer, parse, release} from './models.js';

function describe(model) {
  let triangles=0, shapes=0;
  const images=new Set(), bones=new Set();
  model.scene.traverse(node=>{
    if (!node.isMesh) return;
    const g=node.geometry;
    triangles+=(g.index || g.attributes.position).count/3;
    shapes+=node.morphTargetInfluences?.length||0;
    for (const b of node.skeleton?.bones||[]) bones.add(b.name);
    for (const mat of [].concat(node.material)) {
      for (const v of Object.values(mat)) if (v?.isTexture && v.image) images.add(v.image);
    }
  });
  if (!triangles) throw Error('No visible geometry.');
  return {images:images.size,rig:JSON.stringify([triangles,[...bones].sort(),shapes,
          model.animations.map(c=>[c.tracks.length,Math.round(c.duration*100)])])};
}

// Build a separate GLB in memory. Excluded texture buffers never enter the import request.
async function convert(row, mode) {
  const model=await parse(row);
  const before=describe(model);
  const materials=new Map();
  try {
    const matte=original=>{
      if (materials.has(original)) return materials.get(original);
      const paint=mode==='color';
      const m=new MeshStandardMaterial({
        name:original.name,roughness:1,metalness:0,side:original.side,
        color:paint ? original.color || 0xffffff : 0xcccccc,
        map:paint ? original.map : null,
        vertexColors:paint && original.vertexColors,
        transparent:paint && original.transparent, opacity:paint?original.opacity:1,
        alphaTest:paint?original.alphaTest:0
      });
      materials.set(original,m);
      return m;
    };
    model.scene.traverse(node=>{
      if (!node.isMesh) return;
      node.material=Array.isArray(node.material)?node.material.map(matte):matte(node.material);
      if (mode==='none') node.geometry.deleteAttribute('color');
    });
    if (mode==='color' && row.maps?.some(m=>m.role==='Base color') && ![...materials.values()].some(m=>m.map?.image)) {
      throw Error('Paint was unavailable. Check the external images.');
    }
    const data=await new GLTFExporter().parseAsync(model.scene,{
      binary:true,onlyVisible:false,animations:model.animations
    });
    const file=new File([data],row.name+'.glb',{type:'model/gltf-binary'});
    const output=await parse({format:'GLB',file});
    try {
      const check=describe(output);
      if (before.rig!==check.rig || (mode==='none' && check.images)) {
        throw Error('Conversion changed geometry, rig or animation. Keep the original.');
      }
      return file;
    } finally {release(output.scene)}
  } finally {
    release(model.scene);
    for (const old of materials.keys()) old.dispose();
  }
}

export function importEditor($,post) {
  let viewer, input, output, version=0, urls=[], job=0;
  const panel=$('#edits'), status=$('#editStatus'), save=$('#confirmImport');
  const modes=[...panel.querySelectorAll('[data-mode]')];
  const original=()=>{save.textContent='Import';output=null};
  function clear() {
    version++;job++;
    viewer?.clear();
    urls.forEach(url=>URL.revokeObjectURL(url));
    urls=[];panel.hidden=true;input=null;original();
  }
  async function preview(mode) {
    const pending=++job;
    for (const b of modes) b.setAttribute('aria-pressed',String(b.dataset.mode===mode));
    const edit=mode!=='original';
    original();
    status.textContent=edit?'Preparing edited GLB…':'Loading model…';
    save.disabled=edit;
    try {
      if (!input) return;
      const file=edit ? await convert(input,mode) : null;
      if (pending!==job) return;
      const row=edit?{file,path:'',format:'GLB'}:input;
      viewer ||= createViewer($('#editModel'));
      const info=await viewer.show(row);
      if (pending!==job || !info) return;
      output=file;
      const count=edit?info.textures:input.count;
      status.textContent=(file?.name||row.file.name)+' · '+count+' texture'+(count===1?'':'s')+
        (edit?' · Only this GLB will be saved.':'');
      if (edit) save.textContent='Import edited GLB';
      save.disabled=false;
    } catch(err) {
      if (pending!==job) return;
      status.textContent=edit?'Edit unavailable. '+err.message:'Preview unavailable. '+err.message;
      save.disabled=edit;
    }
  }
  for (const b of modes) b.onclick=()=>preview(b.dataset.mode);
  async function start(chosen) {
    clear();
    if (chosen.length!==1) return;
    const item=chosen[0], all=item.parts?.map(p=>p.file)||[item];
    const files=all.filter(f=>!/\.(glb|fbx)\.studio\.json$/i.test(f.name));
    const models=files.filter(f=>/\.(glb|fbx)$/i.test(f.name));
    if (models.length!==1 || files.length>1 && files.some(f=>!/\.(glb|fbx|png|jpe?g|webp)$/i.test(f.name))) return;
    const file=models[0], current=version;
    panel.hidden=false;
    $('#settingsNote').hidden=all.length===files.length;
    modes.forEach(b=>{b.disabled=true;b.setAttribute('aria-pressed',String(b.dataset.mode==='original'))});
    status.textContent='Checking files…';
    try {
      const info=await post('inspect',{name:file.name},file);
      if (version!==current) return;
      const maps=info.maps||[];
      for (const tex of maps) {
        if (!tex.external) continue;
        const matches=files.filter(f=>f.name.toLowerCase()===tex.name.toLowerCase());
        if (matches.length!==1) throw Error('Check the companion image '+tex.name+'.');
        tex.url=URL.createObjectURL(matches[0]);urls.push(tex.url);
      }
      input={file,format:file.name.split('.').pop().toUpperCase(),path:'',maps,
             count:maps.length,name:item.parts?item.name:file.name.replace(/\.[^.]+$/,'')};
      modes.forEach(b=>b.disabled=false);
      await preview('original');
    } catch(err) {
      if (version===current) status.textContent=err.message;
    }
  }
  return {start,clear,selection:chosen=>output?[output]:chosen};
}
