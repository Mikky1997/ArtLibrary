// Unique per document, even for duplicated tabs. Never treat a hidden tab as closed.
const id=crypto.randomUUID().replaceAll('-','');
let token,seq=0,jobs=0,closed=false;

function report() {
  if(!token)return;
  const state=closed?'closed':jobs?'busy':'open';
  const params=new URLSearchParams({state,name:id,seq:++seq});
  fetch('/api/page?'+params,{
    method:'POST',headers:{'X-Local-Token':token},keepalive:true
  }).catch(()=>{});
}

export function trackPage(localToken) {
  token=localToken;
  report();
  window.addEventListener('pagehide',()=>{closed=true;report()});
  window.addEventListener('pageshow',()=>{closed=false;report()});
  setInterval(()=>{if(!closed)report()},30000);
}

function warn(event) {
  event.preventDefault();
  event.returnValue=true;
}

export function beginWork() {
  if(++jobs===1) {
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
