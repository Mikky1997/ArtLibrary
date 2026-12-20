import {AnimationMixer} from 'three';

// Advance all mixers from the comparison's one render loop. Each clip can run at
// its own speed, or sample the same fraction of a cycle as the group's first clip.
export function timeline(panel,slots,invalidate){
  const players=()=>slots.filter(slot=>slot.player).map(slot=>slot.player);
  let synced=false;
  function transport(parent,name,toggle,move){
    const play=document.createElement('button'), seek=document.createElement('input');
    play.onclick=toggle;
    seek.type='range';seek.min=0;seek.max=1;seek.step=.0001;seek.value=0;
    seek.setAttribute('aria-label',name+' progress');
    seek.oninput=()=>move(+seek.value);
    parent.append(play,seek);
    return (running,progress)=>{
      const label=(running?'Pause':'Play')+' '+name;
      if(play.title!==label){
        play.title=label;play.setAttribute('aria-label',label);
        play.textContent=(running?'Pause':'Play')+(name==='all'?' all':'');
      }
      seek.value=progress;
    };
  }
  const group=transport(panel,'all',()=>{
    const list=players(), play=!list.every(p=>p.playing);
    for(const p of list)p.playing=play;
    invalidate();
  },progress=>{
    for(const p of players()){p.playing=false;p.progress=progress}
    invalidate();
  });
  const sync=document.createElement('button');
  sync.textContent='Sync progress';
  function setSync(value){
    synced=value;
    sync.setAttribute('aria-pressed',String(value));
    if(value){
      const first=players()[0];
      for(const p of players()){p.progress=first.progress;p.playing=first.playing}
    }
    invalidate();
  }
  sync.onclick=()=>setSync(!synced);
  panel.append(sync);panel.hidden=true;
  function attach(slot){
    const {asset,row,info}=slot;
    if(!asset.animations.length)return;
    const mixer=new AnimationMixer(asset.model);
    const p=slot.player={mixer,progress:0,playing:false};
    const clips=document.createElement('select');
    clips.setAttribute('aria-label',row.name+' animation');
    asset.animations.forEach((clip,i)=>clips.add(new Option(clip.name||'Clip '+(i+1),i)));
    const strip=document.createElement('div');strip.className='clipStrip';
    strip.append(clips);info.append(strip);
    p.update=transport(strip,row.name,()=>{
      setSync(false);p.playing=!p.playing;
    },progress=>{
      setSync(false);p.playing=false;p.progress=progress;
    });
    clips.onchange=()=>{
      mixer.stopAllAction();
      const clip=asset.animations[clips.selectedIndex];
      p.action=mixer.clipAction(clip).reset().play();
      p.duration=Math.max(clip.duration,.0001);
      if(!synced){p.playing=false;p.progress=0}
      invalidate();
    };
    clips.onchange();
    panel.hidden=players().length<2;
    if(synced)setSync(true);
  }
  function tick(dt){
    const list=players();
    if(!list.length)return false;
    for(const p of list){
      if(synced && p!==list[0]){
        p.playing=list[0].playing;p.progress=list[0].progress;
      }else if(p.playing)p.progress=(p.progress+dt/p.duration)%1;
      p.action.time=p.duration*Math.min(.999999,p.progress);
      p.mixer.update(0);p.update(p.playing,p.progress);
    }
    group(list.every(p=>p.playing),list[0].progress);
    return list.some(p=>p.playing);
  }
  function dispose(){
    for(const p of players()){p.mixer.stopAllAction();p.mixer.uncacheRoot(p.mixer.getRoot())}
  }
  return {attach,tick,dispose};
}
