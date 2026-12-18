import {createElement, FolderOpen, Github, LockKeyhole, Pencil, Plus, Ellipsis, SlidersHorizontal} from 'lucide';

export function sharing({$,tag,button,post,get,open,toast,settingsChanged}) {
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
      try {await handler(()=>dialog.open && b.isConnected)}
      catch(err) {error.textContent=err.message}
      finally {active.forEach(c=>c.disabled=false);b.textContent=label}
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
  function local(initial=false) {
    const data=get(), path=tag('input'), check=tag('input');
    path.setAttribute('aria-label','Local folder');
    path.value=data.directory||'';
    check.type='checkbox';check.checked=initial;
    const detect=tag('label','detect');
    detect.append(check,'Use the assets folder inside this project if present');
    const save=run('Open folder',async current=>{
      await config('local',{path:path.value.trim(),detect:check.checked});
      if(current()){close(); await open('local',true)}
    });
    path.onkeydown=e=>{if(e.key==='Enter') save.click()};
    modal(initial?'Open My Library':'My Library',[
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
    modal('Add repository',[field('GitHub repository',url),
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
      tag('p','repoName',info.url.replace('https://github.com/','')+' · '+(info.canWrite?'Write':'Read only')),
      field('Folder in this repository',path),suggestions,
      note('Enter a path such as Game/Art or leave it blank for the whole repository. This only changes what you see in the gallery.'),
      ...(info.existing?[note('Changing the folder opens the GitHub version. Link your checkout again to edit locally.')]:[])],
      [cancel(),submit]);
    path.focus();path.select();
  }
  function manage(record) {
    const item=get(), tab=record.tab;
    const path=tag('input');
    path.setAttribute('aria-label','Local checkout');
    const controls=tag('div','menu');
    const change=run('Change art folder',async current=>{
      const info=await config('options',{tab});
      if(current())choose(info,record.folder);
    },'secondary');
    controls.append(change);
    const sections=[tag('p','repoName',record.name+' · '+(item.canWrite?'Write':'Read only')),
      note((record.folder||'Repository root')+'  ·  '+item.branch),controls];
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
    sections.push(note('Removing a tab leaves the repository and local files untouched.'));
    modal('Repository settings',sections,[run('Remove tab',()=>remove(tab),'secondary danger'),action('Done',close)]);
  }
  async function remove(tab) {
    await config('remove',{tab});
    close();settingsChanged(tab);
    await open('local');
  }
  function unavailable(tab,text) {
    modal('Repository unavailable',[tag('p','',text),note('Your local files are still available.')],
      [run('Remove tab',()=>remove(tab),'secondary danger'),cancel(),
       action('Retry',()=>{close();open(tab)},'primary')]);
  }
  function allTabs(list) {
    const menu=tag('div','menu repoMenu');
    for (const repo of list) {
      const b=action(repo.name,()=>{close();open(repo.tab)});
      b.append(tag('small','muted',repo.access||'Open'));
      menu.append(b);
    }
    modal('Repositories',[menu],[action('Close',close)]);
  }
  function tabs(data) {
    const target=$('#creators');
    const mine=action('My Library',()=>open('local'),'');
    mine.setAttribute('aria-pressed',String(data.tab==='local'));
    mine.title=data.tab==='local'?data.directory||'My Library':'My Library';
    const selected=data.tabs.find(t=>t.tab===data.tab);
    const max=innerWidth<540?1:innerWidth<1150?1:innerWidth<1550?2:3;
    const shown=data.tabs.slice(0,max);
    if (selected && !shown.includes(selected)) shown[max-1]=selected;
    target.replaceChildren(mine);
    for(const repo of shown) {
      const role=repo.access==='Write'?'Write':repo.access?'Read only':'Open';
      const b=button('repoTab',repo.name+' · '+role,()=>open(repo.tab));
      const short=repo.name.split('/').pop();
      const duplicate=data.tabs.some(r=>r.tab!==repo.tab && r.name.split('/').pop()===short);
      b.append(createElement(repo.access==='Write'?Pencil:repo.access?LockKeyhole:Github),
        tag('span','clip',duplicate?repo.name:short));
      b.setAttribute('aria-pressed',String(repo.tab===data.tab));
      target.append(b);
    }
    if(data.tabs.length>shown.length) {
      const more=button('icon','More repositories',()=>allTabs(data.tabs));
      more.append(createElement(Ellipsis));target.append(more);
    }
    const plus=button('addRepo','Add repository',add);
    plus.append(createElement(Plus));
    if(!shown.length)plus.append('Add repository');
    target.append(plus);
    const settings=$('#connections');
    settings.disabled=false;
    settings.replaceChildren(createElement(SlidersHorizontal));
    settings.onclick=()=>selected?manage(selected):local();
    const source=$('#source');
    source.replaceChildren();
    if(selected) {
      source.append(tag('strong','clip',selected.name),tag('span','clip',
        (data.canWrite?'Write':'Read only')+' · '+(data.remote?'GitHub':'Local')+' · '+data.branch));
      source.title=(data.directory||selected.folder||'Repository root')+' · '+data.branch;
      if(data.canWrite && data.remote)source.append(action('Link checkout',()=>manage(selected),'link'));
    }
    source.hidden=!selected;
    const identity=$('#activeRepo');
    identity.hidden=!selected;
    identity.textContent=selected?selected.name+' · '+(data.canWrite?'Write':'Read only')+' · '+data.branch:'';
    identity.title=identity.textContent;
    if(selected && !data.remote)source.append(tag('span','location',data.directory));
  }
  async function copy(row) {
    const source=get(), destination=tag('select'), folder=tag('select'), extra=tag('input');
    destination.add(new Option('My Library','local'));
    for(const r of source.tabs) if(r.linked && r.access==='Write') destination.add(new Option(r.name,r.tab));
    let dest;
    const fullPath=note('');
    const update=()=>{fullPath.textContent=dest?[dest.directory,folder.value,extra.value.trim()].filter(Boolean).join('/') : ''};
    extra.placeholder='Optional';
    folder.onchange=extra.oninput=update;
    const copy=run('Copy',async current=>{
      if(!dest)throw Error('Choose a local destination first.');
      const result=await config('copy',{id:row.id,version:row.version,folder:folder.value,
        subfolder:extra.value.trim(),destination:dest.tab,destinationScope:dest.scope});
      if(current()){
        close();
        await open(dest.tab,true,result);
        toast('Copied '+result.path);
      }
    });
    modal('Copy to My Library',[tag('p','repoName',row.path),field('Destination',destination),
      field('Folder',folder),field('New subfolder',extra),fullPath],[cancel(),copy]);
    async function list() {
      const key=destination.value;
      dest=null;folder.replaceChildren();copy.disabled=true;
      try {
        const data=await getLibrary(key);
        if(destination.value!==key)return;
        if(data.empty||data.remote)throw Error('Choose a local folder in My Library first.');
        dest=data;
        fillFolders(folder,data);
        folder.value=data.folders.includes(row.category)?row.category:'';
        update();copy.disabled=false;
        dialog.querySelector('.error').textContent='';
      } catch(err){dialog.querySelector('.error').textContent=err.message}
    }
    destination.onchange=list;await list();
  }
  function addCopy(detail,row) {
    const control=action('Copy to My Library',()=>copy(row),'primary');
    control.id='copyModel';control.disabled=!!row.error||!!row.missing?.length;
    const line=tag('div','controls');
    line.append(createElement(FolderOpen),tag('span','state',row.status||'GitHub'),control);
    detail.append(line);
  }
  return {tabs,local,addCopy,unavailable};
}

export function fillFolders(select,lib) {
  select.replaceChildren(...lib.folders.map(folder=>new Option(folder||lib.label+' (root)',folder)));
}

export async function getLibrary(tab,force=false,etag=null) {
  const response=await fetch('/api/library?'+new URLSearchParams({tab,...(force?{refresh:1}:{})}),{
    headers:etag?{'If-None-Match':etag}:{},cache:'no-store'});
  if(response.status===304)return null;
  const data=await response.json();
  if(!response.ok)throw Error(data.error);
  return {...data,tag:response.headers.get('ETag')};
}
