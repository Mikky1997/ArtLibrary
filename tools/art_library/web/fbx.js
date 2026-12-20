import {mediaPath} from './downloads.js';
import {LoadingManager, MeshStandardMaterial, TextureLoader, SRGBColorSpace} from 'three';
import {FBXLoader} from 'three/examples/jsm/loaders/FBXLoader.js';

// Resolve only known sidecars. Absolute paths embedded on the artist's machine never become requests.
export async function parseFBX(data, row) {
  const manager=new LoadingManager();
  const sources=new Map((row.maps||[]).map(part=>[part.name.toLowerCase(),part]));
  const byRole = key=>(row.maps||[]).find(m=>m.role===key);
  manager.setURLModifier(path=>{
    if (path.startsWith('data:') || path.startsWith('blob:')) return path;
    const source=sources.get(path.split(/[\\/]/).pop().toLowerCase());
    return source ? (source.url || mediaPath(source)) :
      'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==';
  });
  let started=false, ready;
  const loaded=new Promise(resolve=>{ready=resolve});
  manager.onStart=()=>{started=true};
  manager.onLoad=()=>ready();
  const scene=new FBXLoader(manager).parse(data,'');
  const materials=new Set();
  scene.traverse(part=>{
    if (part.isMesh) for (const m of [].concat(part.material)) materials.add(m);
  });
  // Tripo exports separate roughness and metallic JPEGs alongside a Phong material.
  if (materials.size===1 && byRole('Base color')) {
    const original=[...materials][0], textures=new TextureLoader(manager);
    const get=key=>byRole(key) ? textures.load(byRole(key).name) : null;
    const mat=new MeshStandardMaterial({
      color:0xffffff, map:original.map||get('Base color'),
      normalMap:original.normalMap||get('Normal'), roughnessMap:get('Roughness'),
      metalnessMap:get('Metallic'), roughness:byRole('Roughness')?1:.8,
      metalness:byRole('Metallic')?1:0, side:original.side
    });
    mat.map.colorSpace=SRGBColorSpace;
    scene.traverse(part=>{
      if (part.isMesh) part.material=Array.isArray(part.material) ? part.material.map(()=>mat) : mat;
    });
    original.dispose();
  }
  if (started) await loaded;
  // FBXLoader can return the only child in place of its original scene.
  return {scene,animations:scene.animations,
          unitScale:scene.userData.unitScaleFactor??scene.parent?.userData.unitScaleFactor};
}
