import {createElement,Check,Columns2,Layers,Link2,Link2Off,RotateCcw,X} from 'lucide';
import {displayBar,original} from './display.js';
import {comparisonStage} from './compare-stage.js';

export function comparison(ui) {
  const {$,tag,button,press,toast}=ui;
  const tray=$('#compareTray'),picks=$('#comparePicks'),open=$('#compareOpen');
  const selections=new Map();
  let source,rows=[];
  function mark(toggle){
    const on=rows.some(r=>r.id===toggle.dataset.pick);
    press(toggle,on);
    toggle.disabled=!on && rows.length===3;
    toggle.title=toggle.disabled?'Remove a model to select another':(on?'Remove from comparison':'Select for comparison');
  }
  function toggle(row){
    const i=rows.findIndex(r=>r.id===row.id);
    if(i!==-1)rows.splice(i,1);
    else if(rows.length<3)rows.push(row);
    update();
    document.querySelectorAll('#gallery .compareMark').forEach(mark);
  }
  function update(){
    tray.hidden=!rows.length;
    open.disabled=!rows.length;
    open.textContent='Compare ('+rows.length+'/3)';
    picks.replaceChildren(...rows.map(row=>{
      const b=button('picked','Remove '+row.name+' from comparison',()=>toggle(row));
      b.title=row.path;
      b.append(tag('span','clip',row.name),createElement(X));
      return b;
    }));
  }
  function bind(library){
    source=library;
    const saved=selections.get(source.tab);
    rows=[];
    if(saved?.rows.length){
      const current=new Map(source.items.map(r=>[r.id,r]));
      for(const row of saved.rows){
        const found=current.get(row.id);
        if(found && !found.error && found.version===row.version && found.path===row.path &&
            saved.scope===source.scope)rows.push(found);
      }
      if(saved.rows.length!==rows.length)toast('Comparison updated. Select changed models again.');
    }
    selections.set(source.tab,{scope:source.scope,rows});
    for(const key of selections.keys())if(!source.tabs.some(t=>t.tab===key))selections.delete(key);
    update();
  }
  function wrap(tile,row){
    const card=tag('div','modelCard');
    const b=button('compareMark','Compare '+row.name,()=>toggle(row));
    b.dataset.pick=row.id;
    b.append(createElement(Check));mark(b);
    card.append(tile,b);
    return card;
  }
  open.onclick=()=>{
    if(!rows.length)return;
    const dialog=$('#comparison');
    // Leave the inspector's clip at its current pose while the comparison owns playback.
    const playing=$('#transport button');
    if(playing?.textContent==='Pause')playing.click();
    try {show(dialog,rows.map(r=>({...r})),source,ui)}
    catch(error){dialog.close();toast(error.message)}
  };
  return {wrap,bind};
}

function show(dialog,rows,source,{tag,button,press,blender}) {
  function action(label,icon,fn,cls=''){
    const b=button(cls,label,fn);
    if(icon)b.append(createElement(icon));
    if(!cls.includes('icon'))b.append(label);
    return b;
  }
  const group=(...elements)=>{
    const g=tag('div','compareGroup');g.append(...elements);return g;
  };
  const top=tag('div','compareHead'),stage=tag('div','compareStage');
  const names=tag('div','compareNames'),foot=tag('div','compareFoot');
  const linked=action('Linked views',Columns2,()=>layout(false));
  const shared=action('Shared scene',Layers,()=>layout(true));
  const fitEach=action('Fit each',null,()=>size(false));
  const relative=action('Relative size',null,()=>size(true));
  const reset=action('Reset view',RotateCcw,()=>view.reset(),'icon');
  const close=action('Close comparison',X,()=>dialog.close(),'icon');
  const link=action('Unlink',Link2,()=>{view.linked=!view.linked;reflect()});
  const scope=tag('select');scope.setAttribute('aria-label','Apply display settings to');
  scope.add(new Option('All models','all'));
  const sizeNote=tag('span','sizeNote','Unknown file units · fitted');
  sizeNote.title='Relative size needs known units for every model.';
  const bar=displayBar(change=>{
    for(const item of targets()){
      Object.assign(item.settings,change);
      item.display?.apply(change);
    }
    reflect();view.invalidate();
  });
  let active=0;
  const slots=rows.map((row,i)=>{
    const label=(i+1)+' · '+row.name;
    scope.add(new Option(label,i));
    const choose=action(label,null,()=>activate(i),'compareName');
    choose.title=row.path;
    const info=tag('div','compareInfo');
    const chip=tag('div','compareItem');
    chip.append(choose,info);names.append(chip);
    return {row,choose,info,settings:{...original}};
  });
  const open=blender(rows,()=>active);
  const layouts=group(linked,shared), sizing=group(fitEach,relative);
  top.append(tag('h2','','Compare'),layouts,link,reset,open,close);
  const playback=tag('div','comparePlayback');
  foot.append(scope,bar.bar,sizing,sizeNote);
  dialog.replaceChildren(top,names,stage,playback,foot);
  dialog.showModal();
  const single=rows.length===1;
  layouts.hidden=sizing.hidden=scope.hidden=single;
  function targets(){return scope.value==='all'?slots:[slots[+scope.value]]}
  function activate(i){
    if(active===i)return;
    active=i;
    if(scope.value!=='all')scope.value=String(i);
    reflect();
  }
  function layout(scene){
    if(view.scene===scene)return;
    view.scene=scene;view.relative=scene;view.resize();reflect();
  }
  function size(useScale){view.relative=useScale;view.resize();reflect()}
  function reflect(){
    const unknown=slots.some(s=>s.asset&&!s.asset.meters);
    sizeNote.hidden=single||!unknown;
    relative.disabled=unknown;
    press(fitEach,!view.relative||unknown);press(relative,view.relative&&!unknown);
    press(linked,!view.scene);press(shared,view.scene);
    link.hidden=view.scene||single;
    const label=view.linked?'Unlink':'Link';
    link.replaceChildren(createElement(view.linked?Link2:Link2Off),label);
    link.title=label+' cameras';link.setAttribute('aria-label',label);
    slots.forEach((s,i)=>press(s.choose,i===active));
    bar.reflect(targets().map(item=>item.settings));
    view.highlight(active);
  }
  scope.onchange=()=>{if(scope.value!=='all')active=+scope.value;reflect()};
  const view=comparisonStage({stage,slots,source,playback,tag,activate,refresh:()=>reflect()});
  dialog.onclose=()=>{view.dispose();dialog.replaceChildren();dialog.onclose=null};
  reflect();view.start();
}
