// Unique per document, even for duplicated tabs. Never treat a hidden tab as closed.
const id=crypto.randomUUID().replaceAll('-','');
let token,seq=0,jobs=0,closed=false;
let checking=false,failures=0,restarting=false;
export let disconnected=false;

// The updater has its own restart screen and checks the expected new version.
export function updateRestart(active) {
  restarting=active;
  failures=0;
}

function report() {
  if(!token||disconnected)return;
  const state=closed?'closed':jobs?'busy':'open';
  const params=new URLSearchParams({state,name:id,seq:++seq});
  fetch('/api/page?'+params,{
    method:'POST',headers:{'X-Local-Token':token},keepalive:true
  }).catch(()=>{});
}

export function trackPage({token:localToken,session}) {
  token=localToken;
  const dialog=document.querySelector('#stoppedDialog');
  dialog.oncancel=event=>event.preventDefault();
  function stop() {
    if(disconnected)return;
    disconnected=true;
    window.removeEventListener('beforeunload',warn);
    document.querySelectorAll('audio,video').forEach(media=>media.pause());
    dialog.showModal();
    document.title='Art Library has stopped';
  }
  async function check() {
    if(checking||closed||restarting)return;
    checking=true;
    try {
      // Probe without sending the previous session's token or following redirects.
      const response=await fetch('/api/session',{
        cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(3000)
      });
      if(!response.ok)throw Error();
      const next=await response.json();
      if(closed||restarting)return;
      failures=0;
      if(next.root!==session.root || next.profile!==session.profile ||
         !/^[a-f0-9]{32}$/.test(next.instance))return stop();
      if(next.instance!==session.instance) {
        // Rebuild from a clean page with a fresh token, never replay pending writes.
        window.removeEventListener('beforeunload',warn);
        closed=true;
        location.reload();
      } else if(disconnected) {
        disconnected=false;
        dialog.close();
        document.title='Art Library';
        if(jobs)window.addEventListener('beforeunload',warn);
        report();
      }
    } catch {
      if(!closed&&!restarting&&++failures>=2)stop();
    } finally {checking=false}
  }
  report();
  window.addEventListener('pagehide',()=>{closed=true;report()});
  window.addEventListener('pageshow',()=>{closed=false;check();report()});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)check()});
  setInterval(check,1800);
  setInterval(()=>{if(!closed)report()},30000);
}

function warn(event) {
  event.preventDefault();
  event.returnValue=true;
}

export function beginWork() {
  if(++jobs===1&&!disconnected) {
    window.addEventListener('beforeunload',warn);
    report();
  }
  return ()=>{
    if(--jobs===0) {
      window.removeEventListener('beforeunload',warn);
      report();
    }
  };
}
