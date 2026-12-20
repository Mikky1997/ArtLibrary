import {createElement,ChevronDown,ExternalLink} from 'lucide';
import {fillFolders,getLibrary} from './share.js';
import {transfer} from './downloads.js';
import {beginWork} from './lifetime.js';

export function blenderButton({models,active,source,post,toast,updateTabs}){
  const button=document.createElement('button');
  button.className='blenderButton';
  button.title='Open in Blender';
  button.setAttribute('aria-label',button.title);
  button.append(createElement(ExternalLink),'Open in Blender');
  if(models.length>1 || source.remote)button.append(createElement(ChevronDown));
  button.onclick=()=>openBlender(models,active(),source,post,toast,updateTabs);
  return button;
}

function openBlender(models,index,source,post,toast,updateTabs){
  const dialog=document.querySelector('#blenderDialog');
  function element(type,text,cls=''){
    const el=document.createElement(type);el.className=cls;el.textContent=text;return el;
  }
  const heading=element('h2','Open in Blender');
  const target=element('select',''), storage=element('select','');
  target.setAttribute('aria-label','Models to open');storage.setAttribute('aria-label','GitHub files');
  target.add(new Option('Selected · '+models[index].name,'one'));
  target.add(new Option('All compared models ('+models.length+')','all'));
  target.hidden=models.length===1;
  const summary=element('div','','repoName');
  storage.add(new Option('Open temporary copy','temporary'));
  storage.add(new Option('Download and open','download'));
  storage.hidden=!source.remote;
  const help=element('p','','muted');
  const fields=element('div','','blendFields');
  const destination=element('select',''),folder=element('select',''),subfolder=element('input','');
  destination.setAttribute('aria-label','Destination library');
  folder.setAttribute('aria-label','Destination folder');
  subfolder.setAttribute('aria-label','New subfolder');subfolder.placeholder='New subfolder (optional)';
  const browse=element('button','Add local folder','secondary');
  const status=element('div','','download');status.hidden=true;
  const error=element('div','','error');error.setAttribute('role','alert');
  const locate=element('button','Locate Blender…','secondary');locate.hidden=true;
  const cancel=element('button','Cancel','secondary'),run=element('button','Open in Blender','primary');
  const footer=element('footer','');
  footer.append(cancel,run);
  const location=element('output','','repoName');
  fields.append(destination,folder,subfolder,location,browse);
  dialog.replaceChildren(heading,target,summary,storage,help,fields,status,error,locate,footer);
  let dest,busy=false,serial=0;
  const selected=()=>target.value==='one'?[models[index]]:models;
  const keep=()=>source.remote && storage.value==='download';
  const config=(route,body={})=>post(route,{},JSON.stringify(body));
  function update(){
    summary.textContent=selected().map(row=>row.path).join(' · ');
    fields.hidden=!keep();
    location.textContent=dest?[dest.directory,folder.value.replaceAll('/','\\'),subfolder.value.trim()]
      .filter(Boolean).join('\\')+(selected().length>1?' · One numbered folder per model':''):'';
    help.textContent=!source.remote?'Open complete models in a new Blender scene.':
      keep()?'Keep an independent copy with textures in the selected folder. Existing files will be left alone.':
      'Download only these models and their textures for this session. Save your work in Blender.';
    run.disabled=busy || (keep()&&!dest);
    run.textContent=busy?'Opening…':keep()?'Download and open':'Open in Blender';
  }
  function list(tabs){
    destination.replaceChildren();
    for(const t of tabs)if(t.tab!==source.tab && (t.kind==='local'||(t.linked&&t.access!=='Read'))){
      destination.add(new Option(t.name+' · '+(t.directory||t.title),t.tab));
    }
    if(!destination.options.length)destination.add(new Option('Add a local folder first',''));
  }
  async function refresh(){
    const id=++serial;
    error.textContent='';dest=null;folder.replaceChildren();update();
    if(!keep()||!destination.value)return;
    try{
      const data=await config('destination',{tab:destination.value});
      if(id!==serial||!fields.isConnected)return;
      dest=data;fillFolders(folder,data);update();
    }catch(e){if(id===serial)error.textContent=e.message}
  }
  browse.onclick=async()=>{
    browse.disabled=true;
    try{
      const {path}=await config('pick');
      if(!path)return;
      const data=await config('local',{path,detect:false});
      const fresh=await getLibrary(source.tab);
      updateTabs(fresh.tabs);list(fresh.tabs);destination.value=data.tab;
      await refresh();
    }catch(e){error.textContent=e.message}
    finally{browse.disabled=false}
  };
  locate.onclick=async()=>{
    try{
      const result=await config('pick-blender');
      if(result.path){locate.hidden=true;error.textContent='';help.textContent=result.path}
    }catch(e){error.textContent=e.message}
  };
  cancel.onclick=()=>dialog.close();
  dialog.oncancel=e=>{if(busy)e.preventDefault()};
  storage.onchange=destination.onchange=refresh;
  folder.onchange=subfolder.oninput=target.onchange=update;
  list(source.tabs);update();
  run.onclick=async()=>{
    if(busy||run.disabled)return;
    const request={models:selected().map(({id,version,path})=>({id,version,path})),
      mode:source.remote?storage.value:'local'};
    if(keep())Object.assign(request,{destination:dest.tab,destinationScope:dest.scope,
      folder:folder.value,subfolder:subfolder.value.trim()});
    const finish=beginWork();
    const lock=[cancel,locate,browse,target,storage,destination,folder,subfolder];
    busy=true;lock.forEach(b=>b.disabled=true);error.textContent='';update();
    const control=source.remote?transfer(status,source.token):null;
    try{
      const launch=headers=>post('blender',{tab:source.tab,scope:source.scope},JSON.stringify(request),headers);
      await (control?control.run(null,launch):launch({}));
      dialog.close();toast('Opened in Blender');
    }catch(e){
      error.textContent=e.message;
      locate.hidden=!/^(Blender was not found|Could not launch Blender|Blender closed before)/i.test(e.message);
    }finally{
      finish();control?.finish();busy=false;lock.forEach(b=>b.disabled=false);update();
    }
  };
  dialog.showModal();
  if(!source.remote&&models.length===1)run.click();
}
