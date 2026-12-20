import * as THREE from 'three';
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js';
import {renderer,camera,fit,load,release} from './models.js';
import {appearance} from './display.js';
import {transfer,remoteDetails,teamModel} from './downloads.js';
import {disconnected} from './lifetime.js';
import {timeline} from './timeline.js';

function rig(surface,changed){
  const lens=camera(), controls=new OrbitControls(lens,surface), home=lens.position.clone();
  controls.minZoom=.35;controls.maxZoom=12;controls.zoomToCursor=true;
  const rig={surface,lens,controls,home};
  controls.addEventListener('change',()=>changed(rig));
  remember(rig);
  return rig;
}

function remember(rig){
  const {controls,lens}=rig;
  rig.last={theta:controls.getAzimuthalAngle(),phi:controls.getPolarAngle(),zoom:lens.zoom,
    target:controls.target.clone(),rotation:lens.quaternion.clone()};
}

// Share deltas in screen coordinates. Relinking must never snap a corrected model
// to another pane's absolute angle, zoom or center.
function follow(from,to){
  const {last,controls,lens}=from;
  const offset=new THREE.Spherical().setFromVector3(to.lens.position.clone().sub(to.controls.target));
  offset.theta+=controls.getAzimuthalAngle()-last.theta;
  offset.phi+=controls.getPolarAngle()-last.phi;
  offset.makeSafe();
  const pan=controls.target.clone().sub(last.target).applyQuaternion(last.rotation.clone().invert());
  pan.multiplyScalar(to.lens.top/lens.top*last.zoom/to.lens.zoom);
  to.controls.target.add(pan.applyQuaternion(to.lens.quaternion));
  to.lens.position.setFromSpherical(offset).add(to.controls.target);
  to.lens.zoom=THREE.MathUtils.clamp(to.lens.zoom*lens.zoom/last.zoom,.35,12);
  to.lens.updateProjectionMatrix();to.controls.update();
}

async function preview(row,source,control){
  if(!row.remote)return load(row);
  const blob=await remoteDetails(row,source,control);
  const remote=await teamModel(row,control,blob);
  try{return await load(remote.row)}
  finally{remote.dispose()}
}

export function comparisonStage({stage,slots,source,playback,tag,activate,refresh}){
  const canvas=tag('canvas'),panes=tag('div','comparePanes'),whole=tag('div','compareWhole');
  stage.append(canvas,panes,whole);
  const gpu=renderer(canvas);
  gpu.autoClear=false;
  let disposed=false,silent=false,frame=0,last=0;
  const api={relative:false,scene:false,linked:true,resize,reset,start,dispose,invalidate,highlight};
  const transport=timeline(playback,slots,invalidate);
  const shared=rig(whole,changed);
  const views=slots.map((s,i)=>{
    const pane=tag('div','comparePane');
    pane.addEventListener('pointerdown',()=>activate(i));
    panes.append(pane);
    return rig(pane,changed);
  });
  const observer=new ResizeObserver(resize);
  observer.observe(stage);
  function changed(from){
    if(!silent && from!==shared && api.linked){
      silent=true;
      try {for(const to of views)if(to!==from)follow(from,to)}
      finally {silent=false}
    }
    remember(from);invalidate();
  }
  function reset(){
    silent=true;
    for(const r of api.scene?[shared]:views){
      r.controls.target.setScalar(0);r.lens.position.copy(r.home);
      r.lens.zoom=1;r.lens.updateProjectionMatrix();r.controls.update();remember(r);
    }
    silent=false;invalidate();
  }
  function highlight(index){
    views.forEach((r,i)=>r.surface.classList.toggle('current',i===index));
  }
  function resize(){
    if(disposed)return;
    const w=stage.clientWidth,h=stage.clientHeight;
    if(!w||!h)return;
    const ratio=Math.min(devicePixelRatio,2);
    const width=Math.floor(w*ratio),height=Math.floor(h*ratio);
    if(canvas.width!==width||canvas.height!==height)gpu.setSize(width,height,false);
    whole.hidden=!api.scene;
    panes.hidden=api.scene;
    const models=slots.map(s=>s.asset).filter(Boolean);
    if(!models.length){invalidate();return}
    const relative=api.relative&&models.every(a=>a.meters);
    const longest=Math.max(...models.map(a=>a.meters||0));
    const bounds=new THREE.Vector3();
    let span=0;
    for(const asset of models){
      const factor=relative?asset.meters/longest:1;
      asset.placement.scale.setScalar(factor);
      asset.size=asset.aspect.clone().multiplyScalar(factor);
      bounds.max(asset.size);
      span+=asset.size.x;
    }
    let x=-(span+(models.length-1)*.22)/2;
    slots.forEach(({asset},i)=>{
      if(!asset)return;
      if(api.scene){
        asset.placement.position.set(x+asset.size.x/2,(asset.size.y-bounds.y)/2,0);
        x+=asset.size.x+.22;
      }else{
        asset.placement.position.setScalar(0);
        fit(views[i].lens,w/h/slots.length,relative?bounds:asset.size,1.28);
      }
    });
    if(api.scene)fit(shared.lens,w/h,new THREE.Vector3(span+(models.length-1)*.22,bounds.y,bounds.z),1.3);
    invalidate();
  }
  function invalidate(){
    if(!disposed&&!frame)frame=requestAnimationFrame(draw);
  }
  function draw(now){
    frame=0;
    if(disposed||disconnected)return;
    const playing=transport.tick(last?Math.min((now-last)/1000,.1):0);
    last=playing?now:0;
    const w=canvas.width,h=canvas.height;
    gpu.setScissorTest(false);
    gpu.setViewport(0,0,w,h);
    gpu.clear();
    if(!api.scene)gpu.setScissorTest(true);
    slots.forEach((slot,i)=>{
      if(!slot.asset)return;
      if(!api.scene){
        const left=Math.round(w*i/slots.length),width=Math.round(w*(i+1)/slots.length)-left;
        gpu.setScissor(left,0,width,h);gpu.setViewport(left,0,width,h);
      }
      slot.display.draw(gpu,api.scene?shared.lens:views[i].lens);
    });
    if(playing)invalidate();
  }
  async function show(slot){
    const {row,info}=slot;
    const progress=tag('div','download');
    info.replaceChildren(progress);
    const control=slot.control=transfer(progress,source.token);
    progress.querySelector('span').textContent='Loading…';
    if(!row.remote)progress.querySelector('button').hidden=true;
    try{
      const asset=await preview(row,source,control);
      if(disposed||control.cancelled){release(asset.scene);throw Error('Download cancelled.')}
      slot.asset=asset;
      // Keep the inspection lights in the same position for every model.
      asset.placement=new THREE.Group();
      asset.placement.add(asset.frame);
      asset.scene.add(asset.placement);
      slot.display=appearance(asset);
      if(row.missing?.length){
        slot.settings.surface='Solid';
        info.append(tag('span','missingMap','Solid · Missing '+row.missing.join(', ')));
      }
      slot.display.apply(slot.settings);
      transport.attach(slot);
      resize();refresh();
    }catch(error){
      if(disposed)return;
      if(slot.asset){
        slot.display?.dispose();release(slot.asset.scene);slot.asset=null;
      }
      const retry=tag('button','','Retry');
      retry.onclick=()=>show(slot);
      info.replaceChildren(tag('span','missingMap',error.message),retry);
    }finally{control.finish();slot.control=null}
  }
  function start(){resize();for(const slot of slots)show(slot)}
  function dispose(){
    disposed=true;
    cancelAnimationFrame(frame);observer.disconnect();transport.dispose();
    for(const r of [shared,...views])r.controls.dispose();
    for(const slot of slots){
      slot.control?.cancel();slot.display?.dispose();
      if(slot.asset)release(slot.asset.scene);
    }
    gpu.dispose();gpu.forceContextLoss();
  }
  return api;
}
