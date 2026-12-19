import {createElement, FolderOpen, Github, LockKeyhole, Plus, ChevronDown, ChevronRight, ArrowLeft, ArrowRight, SlidersHorizontal, Check} from 'lucide';

import {previews,transfer} from './downloads.js';
import {previewStatus} from './publish.js';

export function sharing({refreshPreviews,$,tag,button,post,get,open,toast,settingsChanged,updateTabs}) {
  const dialog=$('#actionDialog');
  const close=()=>dialog.close();
  const action=(label,handler,cls='secondary')=>{
    const b=button(cls,label,handler);
    b.append(label);
    return b;
  };
  const note=s=>tag('p','muted help',s);
  function field(text,control) {
    const label=tag('label','field',text);
    control.setAttribute('aria-label',text);
    label.append(control);
    return label;
  }
  function modal(title,parts,buttons) {
    const footer=tag('footer'), error=tag('p','error');
    error.setAttribute('role','alert');
    footer.append(...buttons);
    dialog.replaceChildren(tag('h2','',title),...parts,error,footer);
    dialog.oncancel=null;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop=0;
  }
  const cancel=()=>action('Cancel',close);
  function run(label,handler,cls='primary') {
    return action(label, async e=>{
      const b=e.currentTarget, error=dialog.querySelector('.error');
      const active=[...dialog.querySelectorAll('input,select,button')].filter(c=>!c.disabled);
      active.forEach(c=>c.disabled=true);
      error.textContent='';
      b.textContent='Working…';
      if(label==='Copy')dialog.oncancel=e=>e.preventDefault();
      try {await handler(()=>dialog.open && b.isConnected)}
      catch(err) {error.textContent=err.message}
      finally {
        if(b.isConnected)dialog.oncancel=null;
        active.forEach(c=>c.disabled=false);b.textContent=label;
      }
    },cls);
  }
  async function config(name,body={}) {return post(name,{},JSON.stringify(body))}
  function pathPicker(control) {
    const wrap=tag('div','pathPicker');
    control.placeholder='Paste a folder path';
    wrap.append(control,run('Browse',async()=>{
      const {path}=await config('pick');
      if(path)control.value=path;
    },'secondary'));
    return wrap;
  }
  function choices() {
    const list=tag('div','choices');
    for(const [name,description,symbol,handler] of [
      ['Open local folder','Choose a project or any folder on this PC.',FolderOpen,()=>local()],
      ['Add GitHub repository','Browse artwork you have access to on GitHub.',Github,add]
    ]) {
      const b=button('choice',name,handler);
      const text=tag('span');
      text.append(tag('strong','',name),tag('small','muted',description));
      b.append(createElement(symbol),text,createElement(ChevronRight));
      list.append(b);
    }
    return list;
  }
  function addLibrary() {
    modal('Add library',[choices()],[cancel()]);
  }
  function local(onAdded) {
    const path=tag('input'), check=tag('input');
    path.setAttribute('aria-label','Local folder');
    check.type='checkbox';check.checked=true;
    const detect=tag('label','detect');
    detect.append(check,'Use the assets folder inside this project if present');
    const save=run('Open folder',async current=>{
      const result=await config('local',{path:path.value.trim(),detect:check.checked});
      if(!current())return;
      if(onAdded)await onAdded(result);
      else {close(); await open(result.tab,true)}
    });
    path.onkeydown=e=>{if(e.key==='Enter') save.click()};
    modal('Open local folder',[
      note('Choose a folder on this PC. You can work offline without signing in.'),
      pathPicker(path),detect], [cancel(),save]);
    path.placeholder='Choose your project or art folder';
    path.focus();path.select();
  }
  function add() {
    const url=tag('input');
    url.type='url';url.placeholder='https://github.com/owner/repository';
    const next=run('Continue',async current=>{
      const info=await config('options',{url:url.value.trim()});
      if(!current())return;
      if(info.existing){close();await open(info.tab);return}
      choose(info);
    });
    url.onkeydown=e=>{if(e.key==='Enter')next.click()};
    modal('Add GitHub repository',[field('GitHub repository',url),
      note('Sign in with GitHub if prompted. Browsing downloads previews as you open them. Your local library stays separate.')],
      [cancel(),next]);
    url.focus();
  }
  function choose(info,selected=info.suggested) {
    const path=tag('input');
    path.value=selected;
    path.placeholder='Repository root';
    const suggestions=tag('datalist');suggestions.id='repoFolders';
    for (const name of info.folders) suggestions.append(new Option(name,name));
    path.setAttribute('list','repoFolders');
    const submit=run('Open repository',async current=>{
      const folder=path.value.trim().replace(/^\/+|\/+$/g,'');
      const result=await config('open',{url:info.url,folder,checkout:''});
      if(current()){close();await open(result.tab,true)}
    });
    path.onkeydown=e=>{if(e.key==='Enter')submit.click()};
    modal('Choose art folder',[
      tag('p','repoName',info.url.replace('https://github.com/','')+' · '+(info.canWrite?'Preview only · Write available with a local checkout':'Read only')),
      field('Folder in this repository',path),suggestions,
      note('Enter a path such as Game/Art or leave it blank for the whole repository. This only changes what you see in the gallery.'),
      ...(info.existing?[note('Changing the folder opens the GitHub version. Link your checkout again to edit locally.')]:[])],
      [cancel(),submit]);
    path.focus();path.select();
  }
  function manage(record) {
    const item=get(), tab=record.tab;
    const name=tag('input');
    name.value=record.name;
    name.maxLength=60;name.placeholder=record.title;
    const order=item.tabs.map(r=>r.tab);
    let position=order.indexOf(tab);
    const move=(offset)=>{
      order.splice(position,1);position+=offset;order.splice(position,0,tab);
      before.disabled=position===0;
      after.disabled=position===order.length-1;
      at.textContent=(position+1)+' of '+order.length;
    };
    const before=button('icon','Move tab left',()=>move(-1));
    const after=button('icon','Move tab right',()=>move(1));
    before.append(createElement(ArrowLeft));after.append(createElement(ArrowRight));
    const at=tag('span','muted'), reorder=tag('div','reorder');
    reorder.append(tag('span','','Tab position'),before,at,after);
    move(0);
    const sections=[field('Tab name',name)];
    if(order.length>1)sections.push(reorder);
    const size=tag('select'), usage=tag('span','muted');
    for(const [n,label] of [[256,'256 MB'],[512,'512 MB'],[1024,'1 GB']])size.add(new Option(label,n));
    size.value=String(previews.limit/1048576);
    const clear=action('Clear cache',()=>{previews.clear();tick()});
    const budget=tag('div','cacheRow');
    budget.append(usage,clear);
    const shared=tag('input');
    shared.type='checkbox';shared.checked=!!record.sharedPreviews;
    const state=note('');
    const tick=()=>{
      usage.textContent=(previews.bytes/1048576).toFixed(1)+' MB cached';
      clear.disabled=!previews.bytes;
      state.textContent=record.sharedPreviews?previewStatus(tab):'';
    };
    const tickId=setInterval(()=>{if(!dialog.open||!usage.isConnected)clearInterval(tickId);else tick()},700);
    tick();
    const save=run('Save',async current=>{
      const cacheMB=Number(size.value);
      const result=await config('arrange',{tab,name:name.value,order,cacheMB,
        ...(record.kind==='local'?{sharedPreviews:shared.checked}:{})});
      if(current()){
        close();updateTabs(result.tabs);
        previews.resize(cacheMB);
        if(record.kind==='local'&&record.sharedPreviews!==shared.checked){
          toast(shared.checked?'Preparing thumbnails. Include .artlibrary in your next commit.':'Sharing stopped. Existing previews stay in your folder.');
          refreshPreviews();
        }
      }
    });
    name.onkeydown=e=>{if(e.key==='Enter')save.click()};
    const buttons=[run('Close tab',()=>remove(tab),'secondary danger'),cancel(),save];
    const finish=()=>modal('Library settings',[...sections,tag('hr'),
      field('Preview cache',size),budget,note('Applies to all libraries in this window. Displayed models use additional memory.')],buttons);
    if(record.kind==='local') {
      const toggle=tag('label','detect');
      toggle.append(shared,'Share thumbnails');
      sections.push(tag('p','repoName',record.directory),tag('hr'),toggle,
        note('Generate previews in .artlibrary for models and images, including drafts. Git-ignored files are skipped. Commit and push this folder with your art.'),state);
      finish();return;
    }
    const path=tag('input');
    path.setAttribute('aria-label','Local checkout');
    const controls=tag('div','menu');
    const change=run('Change art folder',async current=>{
      const info=await config('options',{tab});
      if(current())choose(info,record.folder);
    },'secondary');
    controls.append(change);
    sections.push(tag('p','repoName',record.title+' · '+(item.canWrite?'Write':'Read only')),
      note((record.folder||'Repository root')+'  ·  '+item.branch),controls);
    if (item.canWrite && item.remote) {
      const link=run('Link checkout',async current=>{
        await config('open',{tab,checkout:path.value.trim()});
        if(current()){close();await open(tab,true)}
      },'secondary');
      sections.push(tag('strong','','Edit on this PC'),note('Choose the matching local Git project. Changes stay on disk until your normal push.'),
        pathPicker(path),link);
    } else if (!item.remote) {
      sections.push(note(item.directory),run('Switch to GitHub preview',async current=>{
        await config('open',{tab,checkout:''});
        if(current()){close();await open(tab,true)}
      },'secondary'));
    }
    finish();
  }

  async function remove(tab) {
    const data=get(), {tabs}=await config('remove',{tab});
    close();settingsChanged(tab);
    if(tab!==data.tab){updateTabs(tabs);return}
    await open('');
  }
  function unavailable(tab,text) {
    modal('Library unavailable',[tag('p','',text),note('Try again or close the tab. Your files stay in place.')],
      [run('Close tab',()=>remove(tab),'secondary danger'),cancel(),
       action('Retry',()=>{close();open(tab)},'primary')]);
  }
  const description=r=>r.kind==='local'?r.directory:r.title+(r.folder?' / '+r.folder:'');
  const role=r=>r.kind==='local'?'Local':r.access==='Write'?(r.linked?'Linked checkout':'Preview only'):r.access?'Read only':'GitHub';
  function allTabs(list) {
    const menu=tag('div','menu repoMenu');
    for (const tab of list) {
      const label=tag('span','tabLabel');
      label.append(tag('strong','clip',tab.name),tag('small','muted clip',description(tab)));
      const b=button('secondary',tab.name+' · '+description(tab),()=>{close();open(tab.tab)});
      b.append(createElement(tab.kind==='local'?FolderOpen:Github),label,tag('small','muted',role(tab)));
      if(tab.tab===get().tab)b.append(createElement(Check));
      menu.append(b);
    }
    modal('All libraries',[menu],[action('Close',close)]);
  }

  let dragging;
  async function reorder(from,to) {
    if(!from||from===to)return;
    const order=get().tabs.map(r=>r.tab);
    const i=order.indexOf(from), j=order.indexOf(to);
    if(i<0||j<0)return;
    order.splice(i,1);order.splice(j,0,from);
    try {updateTabs((await config('arrange',{tab:from,order})).tabs)}
    catch(err){toast(err.message)}
  }
  function tabs(data) {
    const target=$('#creators'), strip=tag('div','tabStrip');
    const selected=data.tabs.find(t=>t.tab===data.tab);
    const names=data.tabs.map(t=>t.name.toLowerCase());
    function distinctName(r) {
      if(r.kind==='github')return r.title;
      const path=r.directory.split(/[\\/]/);
      if(path.at(-1).toLowerCase()==='assets')path.pop();
      if(path.at(-1)===r.name)path.pop();
      const others=data.tabs.filter(t=>t!==r && t.kind==='local' && t.name.toLowerCase()===r.name.toLowerCase());
      let depth=1;
      while(depth<path.length && others.some(t=>t.directory.toLowerCase().includes(path.slice(-depth).join('\\').toLowerCase()+'\\')))depth++;
      return r.name+' · '+(path.slice(-depth).join('\\')||r.directory);
    }
    target.hidden=!data.tabs.length;
    for(const r of data.tabs) {
      const local=r.kind==='local';
      const duplicate=names.indexOf(r.name.toLowerCase())!==names.lastIndexOf(r.name.toLowerCase());
      const label=duplicate?distinctName(r):r.name;
      const b=button('libraryTab '+r.kind,label+' · '+role(r),()=>{if(r.tab!==get().tab)open(r.tab)});
      b.title=description(r)+' · '+role(r);
      b.dataset.tab=r.tab;
      b.append(createElement(local?FolderOpen:Github),tag('span','clip',label));
      if(r.access==='Read')b.append(createElement(LockKeyhole));
      b.setAttribute('aria-pressed',String(r.tab===data.tab));
      b.draggable=true;
      b.ondragstart=e=>{dragging=r.tab;e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('application/x-library-tab',r.tab)};
      b.ondragend=()=>{dragging=null;strip.querySelectorAll('.moving').forEach(c=>c.classList.remove('moving'))};
      b.ondragover=e=>{
        if(!dragging)return;
        e.preventDefault();e.stopPropagation();
        e.dataTransfer.dropEffect='move';b.classList.toggle('moving',dragging!==r.tab);
      };
      b.ondragleave=()=>b.classList.remove('moving');
      b.ondrop=e=>{
        if(!dragging)return;
        e.preventDefault();e.stopPropagation();
        b.classList.remove('moving');reorder(dragging,r.tab);dragging=null;
      };
      strip.append(b);
    }
    const more=button('icon allTabs','All libraries',()=>allTabs(get().tabs));
    more.append(createElement(ChevronDown));
    more.hidden=true;
    const plus=button('addLibrary','Add library',addLibrary);
    plus.append(createElement(Plus));
    const caption=tag('span','','Add library');
    plus.append(caption);
    target.replaceChildren(strip,more,plus);
    // Show whole buttons. Keep the active library visible even at the end of a long list.
    if(data.tabs.length && strip.scrollWidth>strip.clientWidth+1) {
      caption.hidden=true;
      if(strip.scrollWidth>strip.clientWidth+1) {
        more.hidden=false;
        const buttons=[...strip.children], widths=buttons.map(b=>b.offsetWidth);
        let space=strip.clientWidth, index=Math.max(0,data.tabs.indexOf(selected));
        let start=index, end=index;
        space-=widths[index];
        while(start>0 && widths[start-1]+2<=space)space-=widths[--start]+2;
        while(end+1<buttons.length && widths[end+1]+2<=space)space-=widths[++end]+2;
        buttons.forEach((b,i)=>{b.hidden=i<start||i>end});
      }
    }
    const settings=$('#connections');
    settings.disabled=!selected;
    settings.replaceChildren(createElement(SlidersHorizontal));
    settings.onclick=()=>{if(selected)manage(selected)};
    const source=$('#source'), identity=$('#activeRepo');
    source.replaceChildren();
    const repo=selected?.kind==='github';
    source.hidden=identity.hidden=!repo;
    if(repo) {
      const status=(data.remote?(data.canWrite?'Preview only':'Read only'):'Write')+' · '+(data.remote?'GitHub':'Local')+' · '+data.branch;
      source.append(tag('strong','clip',selected.title),tag('span','clip',status));
      source.title=description(selected)+' · '+data.branch;
      if(data.canWrite && data.remote)source.append(action('Link checkout',()=>manage(selected),'link'));
      if(!data.remote)source.append(tag('span','location',data.directory));
      identity.textContent=selected.title+' · '+status;
      identity.title=identity.textContent;
    } else identity.textContent='';
  }

  async function copy(row, preferred) {
    const source=get(), destination=tag('select'), folder=tag('select'), extra=tag('input');
    const targets=source.tabs.filter(r=>r.tab!==source.tab &&
      (r.kind==='local'?r.directory!==source.directory:r.linked && r.access!=='Read'));
    for(const r of targets) {
      const duplicate=targets.some(t=>t!==r && t.name===r.name);
      const label=duplicate?r.name+' · '+description(r):r.name+' · '+role(r);
      destination.add(new Option(label,r.tab));
    }
    if(preferred)destination.value=preferred;
    const addTarget=action('Add local folder',()=>local(async result=>{
      const fresh=await getLibrary(source.tab);
      updateTabs(fresh.tabs);
      if(result.tab===source.tab)throw Error('Choose a different folder from the source library.');
      await copy(row,result.tab);
    }));
    if(!targets.length) {
      modal('Copy to library',[tag('p','repoName',row.path),
        note('Add another local folder or link a writable GitHub checkout to keep an independent copy.')],
        [cancel(),addTarget]);
      return;
    }
    let dest, request=0;
    const fullPath=note('');
    const update=()=>{
      const parts=row.path.split('/').slice(0,-1);
      const maps=(row.maps||[]).filter(m=>m.path && !m.extracted);
      let common=parts.length;
      for(const map of maps) {
        const path=map.path.split('/');
        while(common && parts.slice(0,common).join('/')!==path.slice(0,common).join('/'))common--;
      }
      const nested=row.effect?[row.name]:parts.slice(common);
      fullPath.textContent=dest?[dest.directory,folder.value.replaceAll('/','\\'),extra.value.trim(),
        ...nested,row.path.split('/').pop()].filter(Boolean).join('\\')+(dest.branch?' · '+dest.branch:''):'';
    };
    extra.placeholder='Optional';
    folder.onchange=extra.oninput=update;
    const progress=tag('div','download');progress.hidden=true;
    const submit=run('Copy',async current=>{
      if(!dest||dest.tab!==destination.value)throw Error('Choose a destination first.');
      const copyFiles=headers=>post('copy',{},JSON.stringify({id:row.id,version:row.version,path:row.path,folder:folder.value,
        subfolder:extra.value.trim(),destination:dest.tab,destinationScope:dest.scope}),headers);
      let result;
      if(source.remote){
        const control=transfer(progress,source.token);
        try {result=await control.run(null,copyFiles)}
        finally {control.finish()}
      } else result=await copyFiles();
      if(current()){
        close();
        // Remember the local tab we reveal, without reopening a linked checkout.
        await open(dest.tab,!!dest.branch,result);
        toast('Copied '+result.path);
      }
    });
    const maps=(row.maps||[]).filter(m=>m.id&&!m.extracted).length;
    const includes=maps?maps+' texture file'+(maps===1?'':'s'):row.sources?.length?row.sources.length+' effect files':'';
    modal('Copy to library',[tag('p','repoName',row.path+(includes?'  ·  Includes '+includes:'')),field('Destination',destination),
      field('Folder',folder),field('New subfolder',extra),fullPath,progress],[addTarget,cancel(),submit]);
    async function list() {
      const key=destination.value, current=++request;
      dest=null;folder.replaceChildren();submit.disabled=true;update();
      try {
        const data=await config('destination',{tab:key});
        if(current!==request || !destination.isConnected)return;
        dest=data;
        fillFolders(folder,data);
        folder.value=data.folders.includes(row.category)?row.category:'';
        update();submit.disabled=false;
        dialog.querySelector('.error').textContent='';
      } catch(err){
        if(current===request && destination.isConnected)dialog.querySelector('.error').textContent=err.message;
      }
    }
    destination.onchange=list;await list();
  }
  function addCopy(detail,row) {
    const control=action('Copy to library',()=>copy(row),row.remote?'primary':'secondary');
    control.id='copyModel';control.disabled=!!row.error||!!row.missing?.length;
    let line=detail.querySelector('.controls');
    if(!line) {
      line=tag('div','controls');
      if(row.remote)line.append(tag('span','state',row.status||'GitHub'));
      detail.append(line);
    }
    line.append(control);
  }
  return {tabs,choices,addCopy,unavailable};
}

export function fillFolders(select,lib) {
  select.replaceChildren(...lib.folders.map(folder=>new Option(folder||lib.label+' (root)',folder)));
}

export async function getLibrary(tab,force=false,etag=null) {
  const response=await fetch('/api/library?'+new URLSearchParams({...(tab?{tab}:{}),...(force?{refresh:1}:{})}),{
    headers:etag?{'If-None-Match':etag}:{},cache:'no-store'});
  if(response.status===304)return null;
  const data=await response.json();
  if(!response.ok)throw Error(data.error);
  return {...data,tag:response.headers.get('ETag')};
}
