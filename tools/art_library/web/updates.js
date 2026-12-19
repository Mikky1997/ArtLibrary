import {updateRestart} from './lifetime.js';

// Keep the release check separate from connecting to a user's GitHub libraries.
async function version() {
  const response=await fetch('/api/version',{cache:'no-store',signal:AbortSignal.timeout(2500)});
  if(!response.ok)throw Error('Cannot reach Art Library.');
  return response.json();
}

export async function startupUpdates($,post,toast) {
  let info;
  try {info=await version()} catch {return}
  const requested=location.hash==='#updates';
  if(requested)history.replaceState(null,'',location.pathname+location.search);
  if(requested && !info.enabled)toast('Update checks are disabled for this session.');
  if(!info.enabled)return;
  const dialog=$('#updateDialog'), title=$('#updateHeading'), label=$('#updateVersion');
  const status=$('#updateStatus'),keep=$('#keepVersion'),install=$('#installUpdate');
  const auto=$('#autoUpdate'),manual=$('#appVersion');
  const call=(action,name='')=>post('update',{action,name});
  let offer, busy=false;
  function lock(value) {
    busy=keep.disabled=install.disabled=auto.disabled=value;
  }
  dialog.oncancel=e=>{if(busy)e.preventDefault()};
  function show(release,message) {
    offer=release;
    title.textContent=release?'Update available':'Art Library';
    label.textContent=release?'Art Library '+info.version+' → '+release.version+
      ' · '+Math.ceil(release.size/1048576)+' MB':'Version '+info.version;
    status.textContent=message;
    auto.checked=info.automatic;
    keep.textContent=release?'Keep this version':'Close';
    install.hidden=!release;
    install.textContent='Update now';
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
        show(result,'Your files and saved libraries stay in place. '+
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
    if(!offer)return dialog.close();
    lock(true);
    try {
      await call('keep',offer.version);
      dialog.close();
      toast('Skipped '+offer.version+'. Click Art Library to check again.');
    } catch(err) {status.textContent=err.message}
    finally {lock(false)}
  };
  install.onclick=async()=>{
    lock(true);
    status.textContent='Downloading and verifying Art Library '+offer.version+'…';
    let result;
    try {result=await call('install',offer.version)}
    catch(err) {
      status.textContent=err.message;
      install.textContent='Retry';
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
  manual.title='Art Library '+info.version+' · Check for updates';
  manual.onclick=()=>check(false);
  if(requested)check(false);
  else if(info.automatic)check(true);
  else manual.disabled=false;
}
