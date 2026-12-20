import {updateRestart} from './lifetime.js';
import {transfer} from './downloads.js';

// Keep the release check separate from connecting to a user's GitHub libraries.
async function version() {
  const response=await fetch('/api/version',{cache:'no-store',signal:AbortSignal.timeout(2500)});
  if(!response.ok)throw Error('Cannot reach Art Library.');
  return response.json();
}

export async function startupUpdates($,post,toast,token) {
  let info;
  try {info=await version()} catch {return}
  const running=$('#runningVersion'),manual=$('#appVersion');
  running.textContent='v'+info.version;
  manual.setAttribute('aria-describedby',running.id);
  manual.title='Art Library '+info.version+(info.enabled?' · Check for updates':'');
  const requested=location.hash==='#updates';
  if(requested)history.replaceState(null,'',location.pathname+location.search);
  if(requested && !info.enabled)toast('Update checks are disabled for this session.');
  if(!info.enabled){
    manual.setAttribute('aria-label','Art Library');
    return;
  }
  const dialog=$('#updateDialog'), title=$('#updateHeading'), label=$('#updateVersion');
  const status=$('#updateStatus'),keep=$('#keepVersion'),install=$('#installUpdate');
  const auto=$('#autoUpdate');
  const panel=$('#updateDownload'),hide=$('#hideUpdate'),badge=$('#updateBadge');
  const call=(action,name='',headers={})=>post('update',{action,name},'{}',headers);
  let offer, busy=false, downloading=false, deferred=false;
  function notify(text){
    badge.textContent=text;
    badge.hidden=!text;
    running.hidden=!!text;
    manual.setAttribute('aria-label',text?'Art Library · '+text:'Check for updates');
  }
  function lock(value) {
    busy=keep.disabled=install.disabled=auto.disabled=value;
  }
  hide.onclick=()=>{
    deferred=true;
    dialog.close();
    toast('Click Art Library to return to your download.');
  };
  dialog.oncancel=e=>{
    if(!busy)return;
    e.preventDefault();
    if(downloading)hide.click();
  };
  function show(release,message) {
    offer=release;
    title.textContent=release?.ready?'Update ready':release?'Update available':'Art Library';
    label.textContent=release?'Art Library '+info.version+' → '+release.version+
      ' · '+Math.ceil(release.size/1048576)+' MB':'Version '+info.version;
    status.textContent=message;
    auto.checked=info.automatic;
    keep.textContent=release?'Keep this version':'Close';
    install.hidden=!release;
    install.textContent=release?.ready?'Install update':'Update now';
    if(!dialog.open)dialog.showModal();
  }
  async function check(startup) {
    manual.disabled=true;
    if(!startup)show(null,'Checking for updates…');
    try {
      const result=await call(startup?'startup':'check');
      if(!startup && !dialog.open)return;
      if(result.version) {
        if(startup) {
          // Never cover an import, a settings change or an expanded preview.
          while(document.querySelector('dialog[open]') || document.hidden)
            await new Promise(resolve=>setTimeout(resolve,500));
        }
        show(result,result.ready?'Download verified. Finish any active work before installing.':
          'Your files and saved libraries stay in place. '+
          (info.desktop?'Reopen the desktop window after updating.':'Art Library will restart in this tab.')+
          ' Keep this version skips this release.');
      } else if(!startup)show(null,'You’re using the latest version.');
    } catch(err) {
      if(!startup && dialog.open)show(null,err.message);
    } finally {manual.disabled=false}
  }
  auto.onchange=async()=>{
    lock(true);
    try {
      await call(auto.checked?'enable':'disable');
      info.automatic=auto.checked;
    } catch(err) {auto.checked=info.automatic;status.textContent=err.message}
    finally {lock(false)}
  };
  keep.onclick=async()=>{
    if(!offer || keep.textContent==='Close')return dialog.close();
    lock(true);
    try {
      await call('keep',offer.version);
      offer.ready=false;
      notify('');
      dialog.close();
      toast('Skipped '+offer.version+'. Click Art Library to check again.');
    } catch(err) {status.textContent=err.message}
    finally {lock(false)}
  };
  install.onclick=async()=>{
    if(busy||!offer)return;
    lock(true);
    if(!offer.ready){
      downloading=true;
      deferred=false;
      keep.textContent='Keep this version';
      keep.hidden=install.hidden=true;
      hide.hidden=false;
      title.textContent='Downloading update';
      status.textContent='Keep browsing to install later, or leave this window open to install as soon as the download is verified.';
      notify('Downloading…');
      const control=transfer(panel,token,{
        finishing:'Verifying update…',
        progress:(bytes,total)=>notify('Download '+Math.floor(bytes/total*100)+'%')
      });
      const version=offer.version;
      try {
        const row={name:'Art Library '+version,size:offer.size};
        const result=await control.run(row,headers=>call('download',version,headers));
        if(!result.ready || result.version!==version)throw Error('Check for updates again.');
        offer.ready=true;
      } catch(err) {
        title.textContent=control.cancelled?'Download cancelled':'Download failed';
        status.textContent=control.cancelled?'Your current version is unchanged.':err.message;
        keep.textContent='Close';
        install.textContent='Retry';
        lock(false);
        notify(dialog.open?'':'Retry update');
        if(!dialog.open)toast(title.textContent+'. Click Art Library to retry.');
        return;
      } finally {
        downloading=false;
        control.finish();
        hide.hidden=true;
        keep.hidden=install.hidden=false;
      }
      // Never restart behind a gallery the user has returned to.
      if(deferred || !dialog.open || document.hidden){
        lock(false);
        title.textContent='Update ready';
        status.textContent='Download verified. Finish any active work before installing.';
        install.textContent='Install update';
        notify('Update ready');
        if(!dialog.open)toast('Update ready. Click Art Library to install.');
        return;
      }
    }
    notify('');
    title.textContent='Installing update';
    status.textContent='Checking the new launcher before replacing the current version…';
    let result;
    try {result=await call('install',offer.version)}
    catch(err) {
      title.textContent='Installation paused';
      status.textContent=err.message;
      keep.textContent='Close';
      install.textContent='Retry';
      offer.ready=false;
      lock(false);
      return;
    }
    if(!result.restart) {
      show(null,'Update installed. Close this window and reopen Art Library.');
    } else {
      updateRestart(true);
      status.textContent='Restarting Art Library…';
      let offline=false;
      for(let attempt=0;attempt<90;attempt++) {
        await new Promise(resolve=>setTimeout(resolve,600));
        try {
          const next=await version();
          if(next.root!==info.root)break;
          if(next.version===result.version)return location.reload();
          if(offline)break;
        } catch {offline=true}
      }
      updateRestart(false);
      show(null,'Restart could not be confirmed. Reopen Art Library from the launcher.');
    }
    lock(false);
    auto.disabled=true;
  };
  manual.onclick=()=>{
    if(downloading || !badge.hidden){
      if(!dialog.open)dialog.showModal();
      if(!downloading)notify('');
    } else check(false);
  };
  dialog.addEventListener('close',()=>{
    if(!downloading && offer?.ready)notify('Update ready');
  });
  if(requested)check(false);
  else if(info.automatic)check(true);
  else manual.disabled=false;
}
