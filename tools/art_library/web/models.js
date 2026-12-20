import * as THREE from 'three';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js';
import {MeshoptDecoder} from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import {teamModel,mediaPath} from './downloads.js';
import {parseFBX} from './fbx.js';
import {disconnected} from './lifetime.js';
import {appearance} from './display.js';

// Parse only self-contained GLBs. No model may fetch a path or URL of its own.
const loading = new THREE.LoadingManager();
loading.setURLModifier(url => {
  if (!url.startsWith('blob:') && !url.startsWith('data:')) throw Error('External textures are unavailable.');
  return url;
});
const loader = new GLTFLoader(loading).setMeshoptDecoder(MeshoptDecoder);

function materials(object) {
  return Array.isArray(object.material) ? object.material : [object.material];
}

export function release(model) {
  const cleaned = new Set();
  const dispose = item => {
    if (!item || cleaned.has(item)) return;
    cleaned.add(item);
    item.dispose?.();
    item.source?.data?.close?.();
  };
  model.traverse(part => {
    dispose(part.geometry);
    dispose(part.skeleton);
    for (const mat of materials(part)) {
      if (!mat) continue;
      for (const value of Object.values(mat)) if (value?.isTexture) dispose(value);
      dispose(mat);
    }
  });
}

export function renderer(canvas) {
  const view = new THREE.WebGLRenderer({canvas, alpha:true, antialias:true, powerPreference:'low-power'});
  view.setClearColor(0, 0);
  return view;
}

export async function parse(row) {
  const response = row.file || await fetch(mediaPath(row));
  if (!row.file && !response.ok) throw Error('Model no longer available.');
  const data = await response.arrayBuffer();
  return row.format==='FBX' ? parseFBX(data,row) : loader.parseAsync(data, '');
}

// A GLB node may produce one mesh per material. Only combine primitives
// when the loader identifies their common source object, never by name.
function indexParts(model,associations) {
  const objects=new Map(),parents=new Map(),meshes=[];
  const label=node=>String(node.userData.name||node.name||'').trim();
  const plain=name=>name.replace(/^Style_/i,'').replace(/_/g,' ').replace(/(\D)(\d+)$/,'$1 $2').trim();
  model.traverse(node=>{
    if(!node.isMesh)return;
    let root=node;
    if(associations?.get(node)?.primitives!=null && associations.get(node).nodes==null &&
       associations.get(node.parent)?.meshes!=null)root=node.parent;
    if(!objects.has(root)){
      const raw=label(root),name=plain(raw)||'Part '+(objects.size+1);
      const part={id:'p'+objects.size,raw,name:name[0].toUpperCase()+name.slice(1),groups:new Set()};
      const path=[];
      for(let n=root.parent;n && n!==model;n=n.parent){
        if(n.isBone || !label(n))continue;
        if(!parents.has(n))parents.set(n,{id:'g'+parents.size,name:plain(label(n)),count:0});
        const group=parents.get(n);
        group.count++;part.groups.add(group.id);
        path.unshift(group.name);
      }
      part.path=path.join(' / ');
      objects.set(root,part);
    }
    const owner=objects.get(root);
    const style=/^Style_([a-z]+)(\d+)$/i.exec(owner.raw);
    const normal=node.visible && root.visible;
    const base=style ? !['beard','hair'].includes(style[1].toLowerCase())&&style[2]==='1' : normal;
    meshes.push({node,owner,normal,base});
    // Use layers for isolation so hidden variants can be inspected too.
    node.visible=true;
  });
  for(const root of objects.keys())root.visible=true;
  const parts=[...objects.values()];
  const groups=[...parents.values()].filter(g=>g.count>1 && g.count<parts.length);
  for(const entries of [parts,groups]){
    const used=new Map();
    for(const entry of entries){
      const key=entry.name.toLowerCase();
      if(!used.has(key))used.set(key,[]);
      used.get(key).push(entry);
    }
    for(const same of used.values())if(same.length>1)
      same.forEach((entry,i)=>entry.name+=' · '+(i+1));
  }
  return {parts,groups,meshes};
}

export async function load(row) {
  const glb = await parse(row);
  const model = glb.scene;

  const paint=row.maps?.find(m=>m.id && !m.extracted && m.role==='Base color');
  let color;
  if (paint && row.format==='GLB') {
    color=await new THREE.TextureLoader().loadAsync(paint.url||mediaPath(paint));
    color.colorSpace=THREE.SRGBColorSpace;
    color.flipY=false;
  }
  const frame = new THREE.Group();
  frame.add(model);
  model.rotation.y += THREE.MathUtils.degToRad(row.turn || 0);
  // Godot enables one alternative per slot. Avoid rendering every beard and hairstyle together.
  model.traverse(node => {
    const style = /^Style_([a-z]+)(\d+)$/i.exec(node.userData.name || '');
    if (style) node.visible = style[1] !== 'beard' && style[2] === '1';
    if (color && node.isMesh) {
      const name=node.userData.name || node.name;
      const tint=Object.entries(row.tints||{}).find(([prefix])=>name.startsWith(prefix));
      const mat=new THREE.MeshStandardMaterial({color:tint?.[1]||0xffffff,map:tint?null:color,metalness:0,roughness:.85});
      for (const old of materials(node)) old.dispose();
      node.material=Array.isArray(node.material)?node.material.map(()=>mat):mat;
    }
  });
  const {parts,groups,meshes}=indexParts(model,glb.parser?.associations);
  const hasBase=meshes.some(part=>part.base!==part.normal);
  let span;
  function focus(choice='whole') {
    frame.scale.setScalar(1);frame.position.setScalar(0);
    frame.updateMatrixWorld(true);
    const box=new THREE.Box3();
    for(const {node:part,base,normal,owner} of meshes) {
      // A mesh may itself parent a visible part or its skeleton.
      const show=choice==='whole'?normal:choice==='base'?base:
        choice===owner.id || owner.groups.has(choice);
      part.layers.set(show?0:1);
      if(!show)continue;
      let bounds=part.geometry;
      if(part.isSkinnedMesh || part.isInstancedMesh) {
        part.skeleton?.update();
        bounds=part;
        bounds.computeBoundingBox();
      } else if(!bounds.boundingBox) bounds.computeBoundingBox();
      box.union(bounds.boundingBox.clone().applyMatrix4(part.matrixWorld));
    }
    const center=box.getCenter(new THREE.Vector3());
    const size=box.getSize(new THREE.Vector3());
    span=Math.max(size.x,size.y,size.z);
    if(!(span>0)||!Number.isFinite(span)) throw Error('No visible geometry.');
    frame.scale.setScalar(1/span);
    frame.position.copy(center).multiplyScalar(-1/span);
    return size.divideScalar(span);
  }
  let aspect;
  try {aspect=focus()} catch(err){release(model);throw err}
  const scene = new THREE.Scene();
  scene.add(frame, new THREE.HemisphereLight(0xfff8fa, 0xc4cbea, 1.65));
  for (const [x,y,z,tint,power] of [[-4,6,5,0xffeee0,2.05],[3,3,-3,0xbdd7ff,2.4],[3,-1,4,0xd5e4ff,0.58]]) {
    const light = new THREE.DirectionalLight(tint,power);
    light.position.set(x,y,z);
    scene.add(light);
  }
  const textures=new Set();
  model.traverse(node=>{
    for(const m of materials(node)) if(m) for (const v of Object.values(m)) if(v?.isTexture && v.image) textures.add(v.image);
  });
  const units=row.format==='FBX'?glb.unitScale/100:1;
  return {scene,model,animations:glb.animations||[],textures:textures.size,aspect,focus,hasBase,
          meters:units>0&&Number.isFinite(units)?span*units:null,
          parts,groups,meshes,frame,choice:'whole'};
}

export function camera() {
  const lens = new THREE.OrthographicCamera(-1,1,1,-1,.01,100);
  lens.position.set(-.8,.37,4);
  lens.lookAt(0,0,0);
  return lens;
}

export function fit(lens, ratio, size, padding=1.18) {
  const height = Math.max(size.y + size.z * .09, (size.x + size.z * .2) / ratio, .25) * padding;
  lens.top = height / 2;
  lens.bottom = -lens.top;
  lens.right = lens.top * ratio;
  lens.left = -lens.right;
  lens.updateProjectionMatrix();
}

export function createViewer(canvas) {
  const view = renderer(canvas);
  const lens = camera();
  const orbit = new OrbitControls(lens, canvas);
  orbit.enableDamping = false;
  orbit.minZoom = .35;
  orbit.maxZoom = 12;
  orbit.zoomToCursor = true;
  const origin = lens.position.clone();
  let current, request = 0, player, display;
  function draw() {
    if (!current || !canvas.clientWidth || !canvas.clientHeight) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    const scale = Math.min(devicePixelRatio,2);
    if (canvas.width !== Math.floor(w*scale) || canvas.height !== Math.floor(h*scale)) {
      view.setSize(w*scale,h*scale,false);
    }
    fit(lens, w/h, current.aspect);
    display.draw(view,lens);
  }
  function reset() {
    orbit.target.set(0,0,0);
    lens.position.copy(origin);
    lens.zoom = 1;
    orbit.update();
    draw();
  }
  orbit.addEventListener('change', draw);
  new ResizeObserver(draw).observe(canvas);
  function clear() {
    request++;
    player?.();player=null;
    display?.dispose();display=null;
    if (current) release(current.scene);
    current = null;
    view.clear();
  }
  // Render to a small target in the viewer's own GL context. No second parse,
  // texture upload or visible camera change while a tile is being generated.
  let target;
  function thumbnail(choice) {
    const side=144;
    target ||= new THREE.WebGLRenderTarget(side,side,{colorSpace:THREE.SRGBColorSpace,samples:2});
    const {frame,meshes}=current;
    const scale=frame.scale.clone(),position=frame.position.clone();
    const masks=meshes.map(m=>m.node.layers.mask);
    const pixels=new Uint8Array(side*side*4);
    try {
      display.restore();
      const lens=camera();
      fit(lens,1,current.focus(choice),1.22);
      view.setRenderTarget(target);
      view.render(current.scene,lens);
      view.readRenderTargetPixels(target,0,0,side,side,pixels);
    } finally {
      view.setRenderTarget(null);
      frame.scale.copy(scale);frame.position.copy(position);
      frame.updateMatrixWorld(true);
      meshes.forEach((m,i)=>m.node.layers.mask=masks[i]);
      display.apply({});
    }
    const tile=document.createElement('canvas');
    tile.width=tile.height=side;
    const ctx=tile.getContext('2d'),data=ctx.createImageData(side,side);
    for(let y=0;y<side;y++)data.data.set(pixels.subarray(y*side*4,(y+1)*side*4),(side-1-y)*side*4);
    ctx.putImageData(data,0,0);
    // Contrast for dark materials without changing the part's color.
    let brightness=0,count=0;
    for(let i=0;i<pixels.length;i+=4)if(pixels[i+3]>100){
      brightness+=Math.max(pixels[i],pixels[i+1],pixels[i+2]);
      count++;
    }
    return {url:tile.toDataURL('image/webp',.9),dark:count>0 && brightness/count<86};
  }
  return {clear, reset, draw, thumbnail,
    style(change){if(current){display.apply(change);draw();return display.state}},
    info(){return current && {parts:current.parts,groups:current.groups,base:current.hasBase,choice:current.choice,clips:current.animations.length}},
    focus(choice){
      try {current.aspect=current.focus(choice);current.choice=choice}
      catch {current.aspect=current.focus();current.choice='whole'}
      reset();
      return current.choice;
    },
    async show(row,controls,download) {
    clear();
    const active = request;
    const remote=row.remote?await teamModel(row,download):null;
    let next;
    try {
      if(active!==request)return;
      next=await load(remote?.row||row);
    } finally {remote?.dispose()}
    if (active !== request) {
      release(next.scene);
      return;
    }
    current = next;
    display=appearance(next);
    reset();
    if (controls && current.animations.length) player=playback(controls,current,draw);
    return {textures:current.textures};
  }};
}

// One renderer for all visible cards.
const thumbs = new Map();
let tileView, queue = Promise.resolve();
function enqueue(task) {
  const result=queue.then(task);
  queue=result.catch(()=>{});
  return result;
}
async function renderTile(row, stamp) {
  const key = stamp || JSON.stringify([row.route,row.id,row.version,row.turn,row.tints]);
  if (!thumbs.has(key)) {
    tileView ||= renderer(document.createElement('canvas'));
    const {scene, aspect} = await load(row);
    tileView.setSize(420, 365, false);
    try {
      const lens = camera();
      const portrait = !row.status && row.category === 'Characters';
      fit(lens,420/365,aspect, portrait ? .74 : 1.16);
      if (portrait) {
        lens.position.y += aspect.y*.17;
        lens.lookAt(0,aspect.y*.17,0);
      }
      tileView.render(scene,lens);
      if (thumbs.size >= 96) thumbs.delete(thumbs.keys().next().value);
      thumbs.set(key,tileView.domElement.toDataURL('image/webp',.91));
    } finally {
      release(scene);
    }
  }
  return thumbs.get(key);
}
export function sharedModelTile(row, stamp) {
  return enqueue(()=>renderTile(row,stamp));
}
const visible = new IntersectionObserver(entries => {
  for (const {target, isIntersecting} of entries) {
    if (!isIntersecting) continue;
    visible.unobserve(target);
    enqueue(async () => {
      if (!target.isConnected || disconnected) return;
      target.src = await renderTile(target.item);
    }).catch(error => {
      console.warn('Thumbnail unavailable', error.message);
      target.classList.add('failed');
    });
  }
}, {rootMargin:'120px'});

export function modelTile(target, row) {
  target.item = row;
  visible.observe(target);
}
export function clearTiles() {
  visible.disconnect();
}

function playback(panel, current, draw) {
  const mixer=new THREE.AnimationMixer(current.model);
  const play=document.createElement('button'), clips=document.createElement('select'), seek=document.createElement('input');
  play.textContent='Play'; clips.setAttribute('aria-label','Animation');
  seek.type='range';seek.min=0;seek.step=.001;seek.setAttribute('aria-label','Animation time');
  current.animations.forEach((clip,i)=>clips.add(new Option(clip.name||'Clip '+(i+1),i)));
  panel.replaceChildren(clips,play,seek);panel.hidden=false;
  let action,frame,last;
  function pause() {cancelAnimationFrame(frame);frame=0;play.textContent='Play'}
  function update(now) {
    if (disconnected) return pause();
    mixer.update(Math.min(.1,(now-last)/1000));last=now;
    seek.value=action.time;draw();
    frame=requestAnimationFrame(update);
  }
  clips.onchange=()=>{
    pause();mixer.stopAllAction();
    const clip=current.animations[clips.selectedIndex];
    action=mixer.clipAction(clip).reset().play();
    seek.max=clip.duration;seek.value=0;mixer.update(0);draw();
  };
  play.onclick=()=>{
    if (frame) return pause();
    play.textContent='Pause';last=performance.now();frame=requestAnimationFrame(update);
  };
  seek.oninput=()=>{pause();action.time=Math.min(+seek.value,+seek.max-.00001);mixer.update(0);draw()};
  clips.onchange();
  return ()=>{pause();mixer.stopAllAction();mixer.uncacheRoot(current.model);panel.hidden=true;panel.replaceChildren()};
}
