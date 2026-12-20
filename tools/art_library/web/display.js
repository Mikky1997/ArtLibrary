import * as THREE from 'three';
import {createElement, Box, Grid2X2, Paintbrush, SlidersHorizontal} from 'lucide';

export const original = {surface:'Textured', shade:'Original', wire:false};

// Average face normals at coincident vertices, including seams and unindexed FBX triangles.
// Leave the shared geometry, skin, morph targets and original normals untouched.
function smooth(source) {
  const geometry=source.clone();
  geometry.deleteAttribute('normal');
  const p=geometry.attributes.position, index=geometry.index;
  const groups=new Map(), normals=[], sum=[];
  for(let i=0;i<p.count;i++){
    const key=p.getX(i)+','+p.getY(i)+','+p.getZ(i);
    let normal=groups.get(key);
    if(!normal){normal=new THREE.Vector3();groups.set(key,normal);sum.push(normal)}
    normals.push(normal);
  }
  const a=new THREE.Vector3(),b=new THREE.Vector3(),c=new THREE.Vector3();
  for(let i=0;i+2<(index?.count??p.count);i+=3){
    const x=index?index.getX(i):i, y=index?index.getX(i+1):i+1, z=index?index.getX(i+2):i+2;
    a.fromBufferAttribute(p,x);b.fromBufferAttribute(p,y);c.fromBufferAttribute(p,z);
    const n=b.sub(a).cross(c.sub(a));
    normals[x].add(n);normals[y].add(n);normals[z].add(n);
  }
  for(const n of sum)n.normalize();
  const data=new Float32Array(p.count*3);
  normals.forEach((n,i)=>n.toArray(data,i*3));
  geometry.setAttribute('normal',new THREE.BufferAttribute(data,3));
  return geometry;
}

// Compute edge coverage in the surface shader. The same draw call supplies skinning,
// alpha testing and occlusion, without submitting three separate lines per triangle.
function showEdges(shader){
  shader.vertexShader='varying vec3 artCorner;\n'+shader.vertexShader.replace(
    '#include <begin_vertex>',
    '#include <begin_vertex>\n artCorner = vec3(0.0); artCorner[gl_VertexID % 3] = 1.0;');
  shader.fragmentShader='varying vec3 artCorner;\n'+shader.fragmentShader.replace(
    '#include <colorspace_fragment>',`
      #include <colorspace_fragment>
      vec3 px = artCorner / max(fwidth(artCorner), vec3(1e-6));
      float edge = 1.0 - smoothstep(0.04, 0.84, min(px.x, min(px.y, px.z)));
      gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(0.055, 0.065, 0.08), edge * 0.87);
    `);
}

export function appearance(asset) {
  const base=asset.meshes.map(({node})=>({node,geometry:node.geometry,material:node.material}));
  const variants=new Map(), smoothed=new Map(), triangles=new Map();
  let state={...original};
  function variant(source,g) {
    const {surface,shade,wire}=state;
    if(surface==='Textured' && shade==='Original' && !wire)return source;
    const key=[source.uuid,surface,shade,wire,!!g.attributes.normal].join('/');
    if(!variants.has(key)){
      const m=surface==='Solid'?new THREE.MeshStandardMaterial({
        color:0xbac0cc,roughness:.82,side:source.side
      }):source.clone();
      if(shade==='Flat' || !g.attributes.normal)m.flatShading=true;
      else if(shade==='Smooth')m.flatShading=false;
      if(wire)m.onBeforeCompile=showEdges;
      variants.set(key,m);
    }
    return variants.get(key);
  }
  function restore(){
    for(const {node,material,geometry} of base){node.material=material;node.geometry=geometry}
  }
  function apply(change){
    if(state.wire && (change.wire===false || (change.shade && change.shade!==state.shade))){
      for(const expanded of triangles.values())expanded.dispose();
      triangles.clear();
    }
    state={...state,...change};
    for(const {node,material,geometry} of base){
      if(state.shade==='Smooth' && !smoothed.has(geometry))smoothed.set(geometry,smooth(geometry));
      node.geometry=state.shade==='Smooth'?smoothed.get(geometry):geometry;
      if(state.wire && node.geometry.index){
        // gl_VertexID needs three consecutive corners per triangle.
        const g=node.geometry;
        if(!triangles.has(g))triangles.set(g,g.toNonIndexed());
        node.geometry=triangles.get(g);
      }
      const map=m=>variant(m,node.geometry);
      node.material=Array.isArray(material)?material.map(map):map(material);
    }
  }
  function draw(renderer,lens){
    renderer.render(asset.scene,lens);
  }
  function dispose(){
    restore();
    for(const resource of [...variants.values(),...smoothed.values(),...triangles.values()])resource.dispose();
  }
  return {apply,draw,dispose,restore,get state(){return state}};
}

export function displayBar(change) {
  const bar=document.createElement('div'), buttons={};
  bar.className='displayBar';
  bar.setAttribute('role','group');
  bar.setAttribute('aria-label','Model display');
  function add(name,symbol,fn){
    const b=document.createElement('button');
    b.type='button';b.title=name;b.setAttribute('aria-label',name);
    const icon=createElement(symbol);icon.setAttribute('aria-hidden','true');
    b.append(icon);
    const label=document.createElement('span');label.textContent=name;b.append(label);
    b.onclick=fn;bar.append(b);buttons[name]=b;
  }
  add('Solid',Box,()=>change({surface:'Solid'}));
  add('Textured',Paintbrush,()=>change({surface:'Textured'}));
  add('Wireframe',Grid2X2,()=>change({wire:buttons.Wireframe.getAttribute('aria-pressed')!=='true'}));
  const label=document.createElement('label');
  label.append(createElement(SlidersHorizontal));
  const shade=document.createElement('select');
  shade.setAttribute('aria-label','Shading');shade.title='Shading';
  for(const name of ['Original','Flat','Smooth','Mixed']){
    const option=new Option(name,name);option.disabled=option.hidden=name==='Mixed';shade.add(option);
  }
  shade.onchange=()=>change({shade:shade.value});
  label.append(shade);bar.append(label);
  function reflect(states){
    for(const [name,b] of Object.entries(buttons)){
      const on=states.filter(s=>name==='Wireframe'?s.wire:s.surface===name).length;
      b.setAttribute('aria-pressed',on===0?'false':on===states.length?'true':'mixed');
    }
    shade.value=states.every(s=>s.shade===states[0].shade)?states[0].shade:'Mixed';
  }
  reflect([original]);
  return {bar,reflect};
}
