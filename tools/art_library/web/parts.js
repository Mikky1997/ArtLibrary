// Keep this panel attached to the preview stage, including in expanded view.
export function partBrowser({$,stage,tag,press,toast,update}){
  const tools=$('#modelTools'),toggle=$('#toggleParts'),panel=$('#partPanel');
  const whole=$('#wholeModel'),base=$('#baseModel'),search=$('#partSearch');
  const grid=$('#partGrid'),all=$('#allParts'),groups=$('#partGroups');
  const prev=$('#prevPart'),next=$('#nextPart'),title=$('#currentPart');
  let viewer,info,selected,category,results=[],activeTile;
  let frame;
  const cache=new Map(),pending=new Set();
  // Retain only visible images on the page. A small LRU covers backtracking.
  const observer=new IntersectionObserver(entries=>{
    for(const {target,isIntersecting} of entries){
      if(panel.hidden || !grid.contains(target))continue;
      if(isIntersecting && target.getClientRects().length){
        pending.add(target);
      }else{
        pending.delete(target);
        target.removeAttribute('src');
      }
    }
    schedule();
  },{root:grid});
  function schedule(){
    if(frame || !pending.size)return;
    frame=requestAnimationFrame(()=>{
      frame=0;
      for(const img of pending){
        pending.delete(img);
        if(!img.isConnected || panel.hidden)continue;
        const id=img.dataset.id;
        let tile=cache.get(id);
        const fresh=!tile;
        if(fresh){
          try {tile=viewer.thumbnail(id)}
          catch {img.hidden=true;continue}
        }
        cache.delete(id);
        cache.set(id,tile);
        if(cache.size>80)cache.delete(cache.keys().next().value);
        img.classList.toggle('darkPart',tile.dark);
        img.src=tile.url;
        if(fresh)break;
      }
      schedule();
    });
  }
  function stop(){
    observer.disconnect();pending.clear();
    cancelAnimationFrame(frame);frame=0;
  }
  function clear(){
    stop();cache.clear();
    tools.hidden=panel.hidden=true;
    toggle.setAttribute('aria-expanded','false');
    grid.replaceChildren();
    info=viewer=selected=category=activeTile=null;
    results=[];search.value='';
  }
  function bind(instance,data){
    if(info?.parts===data.parts){update(selected?.name);return}
    clear();
    if(data.parts.length<2)return;
    viewer=instance;info=data;
    tools.hidden=false;
    toggle.querySelector('span').textContent='Parts · '+info.parts.length;
    base.hidden=!info.base;
    all.hidden=groups.hidden=!info.groups.length;
    refresh();
  }
  function refresh(){
    const choice=info.choice;
    press(whole,choice==='whole');press(base,choice==='base');
    press(groups,!!category);press(all,!category);
    const index=results.indexOf(selected);
    if(activeTile)press(activeTile,false);
    activeTile=index<0?null:grid.children[index];
    if(activeTile)press(activeTile,true);
    const label=selected?.name||(choice==='base'?'Base model':'Full model');
    title.textContent=category?.id && selected!==category?category.name+' / '+label:label;
    title.title=selected?.path?[selected.path,selected.name].join(' / '):title.textContent;
    $('#partPosition').textContent=index<0?String(results.length):(index+1)+' / '+results.length;
    next.disabled=prev.disabled=!results.length;
    update(selected?.name);
  }
  function show(entry,choice=entry?.id||'whole'){
    info.choice=viewer.focus(choice);
    selected=info.choice===choice?entry:null;
    if(info.choice!==choice)toast('This part has no visible geometry.');
    refresh();
  }
  function choose(entry){
    if(entry.count){
      category=entry;
      search.value='';
      render();
      grid.querySelector('button')?.focus({preventScroll:true});
    }
    show(entry);
  }
  function render(){
    stop();
    const q=search.value.trim().toLowerCase();
    const source=category==='groups'?info.groups:info.parts;
    results=source.filter(entry=>(!category?.id || entry.groups.has(category.id)) &&
      (!q || [entry.name,entry.raw,entry.path].join(' ').toLowerCase().includes(q)));
    const fragment=document.createDocumentFragment();
    for(const entry of results){
      const tile=tag('button','partTile');
      tile.title=[entry.path,entry.name].filter(Boolean).join(' / ');
      tile.setAttribute('aria-label',entry.name);
      press(tile,false);
      const img=tag('img');
      img.alt='';img.dataset.id=entry.id;
      tile.append(img,tag('span','clip',entry.name));
      if(entry.count)tile.append(tag('small','',entry.count+' parts'));
      tile.onclick=()=>choose(entry);
      fragment.append(tile);
    }
    if(!results.length)fragment.append(tag('p','muted','No matching parts. Try another name.'));
    grid.replaceChildren(fragment);
    grid.scrollTop=0;
    for(const img of grid.querySelectorAll('img'))observer.observe(img);
    refresh();
  }
  function reset(choice,mode=null){
    category=mode;search.value='';
    show(null,choice);
    if(panel.hidden)grid.replaceChildren();
    else render();
  }
  function step(delta){
    if(!results.length)return;
    const index=results.indexOf(selected);
    const nextIndex=index===-1?(delta>0?0:results.length-1):(index+delta+results.length)%results.length;
    show(results[nextIndex]);
    reveal();
    if(grid.contains(document.activeElement))activeTile?.focus({preventScroll:true});
  }
  function reveal(){
    if(!activeTile || panel.hidden)return;
    const rect=activeTile.getBoundingClientRect(),box=grid.getBoundingClientRect();
    if(rect.top<box.top)grid.scrollTop+=rect.top-box.top;
    else if(rect.bottom>box.bottom)grid.scrollTop+=rect.bottom-box.bottom;
  }
  function key(e){
    if(!info || panel.hidden || e.altKey || e.metaKey || e.ctrlKey ||
       !['ArrowLeft','ArrowRight'].includes(e.key) ||
       e.target.closest('input,select,textarea,[contenteditable],dialog:not(#full)') ||
       document.querySelector('dialog[open]:not(#full)'))return false;
    e.preventDefault();step(e.key==='ArrowLeft'?-1:1);
    return true;
  }
  toggle.onclick=()=>{
    panel.hidden=!panel.hidden;
    toggle.setAttribute('aria-expanded',String(!panel.hidden));
    if(panel.hidden)stop();
    else if(!grid.childElementCount)render();
    else {
      for(const img of grid.querySelectorAll('img'))observer.observe(img);
      reveal();
    }
  };
  whole.onclick=()=>reset('whole');
  base.onclick=()=>reset('base');
  all.onclick=()=>reset('whole');
  groups.onclick=()=>reset('whole','groups');
  search.oninput=()=>{
    category=null;
    show(null);
    render();
  };
  prev.onclick=()=>step(-1);
  next.onclick=()=>step(1);
  function move(parent){
    const scroll=grid.scrollTop;
    const anchor=grid.querySelector('img[src]')?.parentElement;
    const offset=anchor && anchor.getBoundingClientRect().top-grid.getBoundingClientRect().top;
    const selectedVisible=activeTile && activeTile.querySelector('img[src]');
    parent.prepend(stage);
    if(!panel.hidden)requestAnimationFrame(()=>{
      if(anchor && grid.contains(anchor)){
        grid.scrollTop+=anchor.getBoundingClientRect().top-grid.getBoundingClientRect().top-offset;
      }else grid.scrollTop=scroll;
      if(selectedVisible)reveal();
    });
  }
  return {key,bind,move,clear};
}
