import {createElement,LockKeyhole,ChevronDown,MoreHorizontal,FileSearch} from 'lucide';

export function fileActions({$,tag,button,post,toast,snapshot,redraw,changed}) {
  let report, previous, usageTag, checking=false;
  const undoByScope=new Map();
  const scan=$('#scan'), dialog=$('#actionDialog');
  const lock=()=>createElement(LockKeyhole);
  const action=(name,perform,cls='secondary')=>{
    const b=button(cls,name,perform);
    b.textContent=name;
    return b;
  };
  function close() {dialog.close()}
  function modal(title, body, buttons) {
    const footer=tag('footer');
    footer.append(...buttons);
    dialog.replaceChildren(tag('h2','',title),...body,footer);
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop=0;
  }
  function showReport() {
    const heading = report.pending?'Checking saved references…':report.time ? report.scenes+' saved scenes indexed' : 'Usage unknown';
    const lines=[...report.issues,...report.missing];
    modal(heading,[
      tag('p','muted',report.time ? new Date(report.time).toLocaleString() : ''),
      ...lines.map(line=>tag('p','error',line)),
      ...(!lines.length?[tag('p','',report.pending?'Keep browsing while Studio checks the project.':'Select an asset to see saved links. The record updates automatically after you save.')]:[])
    ],[...(lines.length?[action('Copy for Codex',async()=>{
      try {
        await navigator.clipboard.writeText('Trace these unresolved saved Godot references. List the exact assets and scenes affected. Preserve all files.\n'+lines.join('\n'));
        close();toast('Copied the scan findings for review.');
      } catch {toast('Select the scan findings to copy them.')}
    })]:[]),action('Rebuild',rebuild),action('Close',close)]);
  }
  function pending(){
    return snapshot()?.project && (!report || report.pending || report.revision!==snapshot().revision && report.time);
  }
  function status() {
    scan.replaceChildren(createElement(FileSearch),pending()?'Checking…':report?.issues?.length?'Usage unknown':'Where Used');
    scan.title='Saved references · Rebuild index';
  }
  async function run() {
    if(!snapshot()?.project || checking)return;
    checking=true;
    const {tab,scope}=snapshot();
    try {
      const response=await fetch('/api/usage?'+new URLSearchParams({tab,scope}),{cache:'no-store',headers:usageTag?{'If-None-Match':usageTag}:{}});
      if(snapshot().scope!==scope||response.status===304)return;
      if(!response.ok)throw Error();
      const value=await response.json();
      if(snapshot().scope!==scope)return;
      usageTag=response.headers.get('ETag');
      report={uses:{},issues:[],missing:[],...value};
      status();
      redraw();
    } catch {
      if(snapshot().scope===scope){report=null;usageTag=null;status()}
    } finally {checking=false}
  }
  async function rebuild(){
    const {scope}=snapshot();
    close();
    try {
      await post('scan',{});
      if(snapshot().scope!==scope)return;
      usageTag=null;
      report={pending:true,issues:[],missing:[],uses:{}};
      status();redraw();
      toast('Rebuilding saved references in the background.');
    } catch(e) {toast(e.message)}
  }
  scan.onclick=()=>report?showReport():run();
  setInterval(()=>{if(!document.hidden && !document.querySelector('dialog[open]'))run()},1500);
  function mark(tile,row) {
    if(pending())return;
    const uses=report?.uses[row.id] || [];
    const scenes=uses.filter(u=>u.kind==='Scene').length;
    if (!uses.length) return;
    const badge=tag('span','badge');
    badge.append(lock(), scenes ? 'In Game · '+scenes : 'Referenced');
    tile.append(badge);
  }
  function showUses(row) {
    const uses=report.uses[row.id]||[];
    const scenes=uses.filter(u=>u.kind==='Scene');
    const other=uses.filter(u=>u.kind!=='Scene');
    const lines=[tag('p','muted',row.name+' · '+scenes.length+' saved scene'+(scenes.length===1?'':'s'))];
    function link(use) {
      const line=tag('details','usage');
      const head=tag('summary');
      head.append(tag('strong','',use.kind+' · '+use.path));
      line.append(head);
      for (const step of use.via) line.append(tag('p','muted',step));
      return line;
    }
    if(pending())lines.push(tag('p','error','Checking for changes…'));
    lines.push(...scenes.map(link));
    if(other.length) {
      const group=tag('details','usage otherUses');
      group.append(tag('summary','','Tests and resources · '+other.length),...other.map(link));
      lines.push(group);
    }
    lines.push(tag('p','muted',uses.length?
      'Expand a link to trace it. Remove all saved references, including tests, before moving or deleting this file.':
      'No saved references found.'));
    modal('Where Used',lines,[action('Rebuild',rebuild),action('Close',close)]);
  }
  function undo(token,scope) {
    undoByScope.set(scope,token);
    if(snapshot()?.scope!==scope)return;
    const el=$('#undoBar');
    el.hidden=false;
    el.replaceChildren(tag('span','','Moved to Trash'),action('Undo',async()=>{
      try {
        const result=await post('change',{},JSON.stringify({action:'undo',undo:token}));
        undoByScope.delete(scope);
        if(snapshot().scope!==scope)return;
        el.hidden=true;
        await changed(result);
        toast(result.message);
      } catch(err) {toast(err.message)}
    }),action('Dismiss',()=>{undoByScope.delete(scope);el.hidden=true},''));
  }
  async function apply(row,type,extra={}) {
    close();
    if (previous) return;
    const {scope}=snapshot();
    previous=row.id;
    const body={action:type,id:row.id,version:row.version,path:row.path,...extra};
    try {
      const result=await post('change',{},JSON.stringify(body));
      if(result.undo)undo(result.undo,scope);
      if(snapshot().scope!==scope)return;
      if (result.conflict) {
        const c=result.conflict;
        const options=[action('Cancel',close),action('Keep Both',()=>apply(row,type,{choice:'both',previous:c.version}),'primary')];
        if (!c.locked && !c.companions && row.format!=='FBX') options.splice(1,0,action('Replace',()=>apply(row,type,{choice:'replace',previous:c.version})));
        modal('A version is already approved',[
          tag('p','',c.name+' · '+(c.size/1048576).toFixed(2)+' MB'),
          tag('p','muted','Incoming '+row.format+' · '+(row.size/1048576).toFixed(2)+' MB'),
          tag('p','',c.locked?'The approved version is in use. Keep both and switch the references first.':
              c.companions?'Keep both to preserve the approved model’s settings and textures.':
              row.format==='FBX'?'Keep both packages to preserve external textures.':'Replace updates the approved file. Keep Both gives the new file its own name.')
        ],options);
        return;
      }
      if (!result.undo)toast(result.message);
      await changed(result);
      if (report) await run(false);
    } catch(err) {
      toast(err.message);
      if(snapshot().project) await run(false);
    } finally {previous=null}
  }
  function menu(row) {
    const fields=tag('div','menu');
    fields.append(action('Rename',()=>{
      const input=tag('input');
      input.value=row.effect?row.name:row.path.split('/').pop().replace(/\.[^.]+$/,'');
      input.setAttribute('aria-label','File name');
      modal('Rename file',[input],[action('Cancel',close),action('Rename',()=>apply(row,'rename',{name:input.value}),'primary')]);
      input.select();
    }));
    if (!row.effect) fields.append(action('Move to folder',()=>{
      const select=tag('select');
      select.setAttribute('aria-label','Destination');
      for (const f of snapshot().folders) if (f!==row.category) select.add(new Option(f||snapshot().label+" (root)",f));
      modal('Move to folder',[select,tag('p','muted','Move the file and its required textures together.')],
            [action('Cancel',close),action('Move',()=>apply(row,'move',{category:select.value}),'primary')]);
    }));
    if (row.status==='Approved') fields.append(action('Return to Not Approved',()=>apply(row,'unapprove')));
    fields.append(action('Move to Trash',()=>{
      if (!row.sources?.length) return apply(row,'delete');
      modal('Move effect to Trash?',[
        tag('p','','Includes the preview and '+row.sources.length+' source files.'),
        ...row.sources.map(name=>tag('p','muted',name))
      ],[action('Cancel',close),action('Move to Trash',()=>apply(row,'delete'),'secondary danger')]);
    },'secondary danger'));
    modal(row.name,[fields],[action('Close',close)]);
  }
  function details(parent,row) {
    const uses=report?.uses[row.id]||[];
    const scenes=uses.filter(u=>u.kind==='Scene').length;
    const line=tag('div','controls');
    if (row.status) line.append(tag('span','state',row.status));
    if (pending()) {
      line.append(tag('span','muted','Checking game…'));
    } else if (report) {
      if (uses.length) {
        const badge=action(scenes?'In Game · '+scenes:'Referenced',()=>showUses(row),'use');
        badge.title='Where Used';
        badge.prepend(lock()); badge.append(createElement(ChevronDown));
        line.append(badge);
      } else {
        const partial=report.issues.length>0;
        line.append(action(partial?'Usage unknown':'No references',
          partial?showReport:()=>showUses(row),'usageLink'));
      }
    }
    if (!uses.length && !pending() && !report?.issues.length) {
      if (row.status==='Not Approved' && !row.error && !row.missing?.length) {
        line.append(action('Approve',()=>apply(row,'approve'),'primary'));
      }
      const opts=button('icon','Manage file',()=>menu(row));
      opts.append(createElement(MoreHorizontal));
      line.append(opts);
    }
    if (line.children.length) parent.append(line);
  }
  function reset() {
    report=null;usageTag=null;
    $('#undoBar').hidden=true;
    const scope=snapshot()?.scope;
    if(undoByScope.has(scope))undo(undoByScope.get(scope),scope);
  }
  return {details,mark,run,status,reset};
}
