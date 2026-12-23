import {lang,R} from './review-text.js';
const $=selector=>document.querySelector(selector);
const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=v=>Number(v).toLocaleString(lang(),{maximumFractionDigits:3});
function ready(r){return r?.status==='done'&&/^[a-f0-9]{32}$/.test(r.id)}
function describe(r){
 if(!ready(r))return R('waiting');
 return [R(r.combined?'combined':r.mode),R('count',r.combined?12:1+(r.views?.length||Number(!!r.side))),R(r.auto?'auto':'base'),new Date(r.created*1000).toLocaleString(lang(),{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'})].join(' · ')
}

export function installReview({req,modal,closeModal,toast,createViewport,current,reviewTarget,epoch,busy,showRevision}){
 const auto=$('#autoCheck'),launch=$('#reviewOpen'),alert=$('#reviewAlert'),info=$('#autoInfo');
 const identity=$('#identityRange'),ear=$('#earCheck'),profile=$('#profileSide'),distance=$('#distanceInput'),chest=$('#chestRange');
 let state={pending:[],active:null,serial:0},last='',locked=false,spinning=false,serial=0,first=true;
 const ask=async(action,data)=>(await req('review/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})).json();
 const read=async suffix=>(await req('review/'+suffix)).json();
 const fail=e=>{
   const target=$('#reviewError');
   const msg=window.GNM_LANG.t(e.message);if(target)target.textContent=msg;else toast(msg);
 };
 const bind=(sel,fn)=>{const el=$(sel);if(el)el.onclick=async()=>{try{await fn(el)}catch(e){fail(e)}}};
 function update(){
   const r=current();
   const chestPercent=chest.value+'%';
   $('#chestValue').textContent=chestPercent;
   chest.setAttribute('aria-valuetext',chestPercent);
   const bodyResult=ready(r)&&r.combined;
   const chestChanged=bodyResult&&(r.chest??0)!==chest.valueAsNumber;
   const chestStatus=$('#chestStatus');
   const skipped=bodyResult&&r.stats?.chestApplied===false;
   chestStatus.hidden=!bodyResult||(!chestChanged&&r.chest!=null&&!skipped);
   chestStatus.textContent=chestChanged?R('changed',r.chest??0):skipped?R('kept'):bodyResult&&r.chest==null?R('legacy'):'';
   const percent=identity.value+'%';
   $('#identityValue').textContent=percent;
   identity.setAttribute('aria-valuetext',percent);
   const legacy=r?.combined&&r.profileSide==null;
   $('#profileLegacy').hidden=!legacy;
   const hasShape=r?.combined||r?.portrait;
   const used=hasShape?r.stats?.profileUsed:undefined;
   const result=$('#profileResult');
   result.hidden=used===undefined;
   result.textContent=used===0&&r.portrait&&!r.views?.some(i=>i===2||i===6)?R('front'):used===0?R('unstable'):used===2?R('left'):used===6?R('right'):'';
   const shapeChanged=hasShape&&((r.identity??0)!==identity.valueAsNumber||Boolean(r.earDetail)!==ear.checked||
      legacy||(r.profileSide??'auto')!==profile.value||r.distance!==distance.valueAsNumber);
   auto.disabled=busy();info.firstChild.nodeValue=R(r?.autoReport?'result':'criteria');
   info.classList.toggle('hasMetrics',!!r?.autoReport);
   $('#create span').textContent=ready(r)&&((r.auto!==undefined&&Boolean(r.auto)!==auto.checked)||
      (r.mode==='body'&&Boolean(r.skinFill)!==$('#skinCheck').checked)||shapeChanged||chestChanged)?R('redo'):!$('#combined').hidden?R('both'):!$('#faceLegacy').hidden?R('four'):R('build');
 }
 auto.onchange=update;
 $('#skinCheck').onchange=update;
 chest.oninput=chest.onchange=update;
 identity.oninput=identity.onchange=ear.onchange=profile.onchange=distance.oninput=distance.onchange=update;
 function metricName(label){
   const names={
     '정면 몸통 윤곽 오차':['Torso outline · front','胴体輪郭の誤差','正面躯干轮廓误差'],
     '화면 왼쪽 다리 오차':['Leg · screen left','画面左の脚の誤差','画面左腿误差'],
     '화면 오른쪽 다리 오차':['Leg · screen right','画面右の脚の誤差','画面右腿误差'],
     '옆면 윤곽 오차':['Profile error','側面輪郭の誤差','侧面轮廓误差'],
     '변경 부위 교차 면 쌍':['Intersecting face pairs','交差する面のペア','相交面数对'],
     '턱·목 90° 초과 접힘':['Jaw & neck folds over 90°','顎・首の90°超の折れ','下颌和颈部超过90°的折痕'],
     '귀 90° 초과 접힘':['Ear folds over 90°','耳の90°超の折れ','耳部超过90°的折痕'],
     '코 측면 윤곽 오차':['Nose profile error','鼻の側面誤差','鼻部侧面轮廓误差'],
     '입술 측면 윤곽 오차':['Lip profile error','唇の側面誤差','嘴唇侧面轮廓误差'],
     '턱 측면 윤곽 오차':['Chin profile error','顎の側面誤差','下巴侧面轮廓误差']
   };
   return names[label]?.[['en','ja','zh-CN'].indexOf(lang())]??window.GNM_LANG.t(label)
 }
 function metrics(){
   const r=current(),a=r?.autoReport;
   let html='<p class="sub">'+R('later')+'</p>';
   if(a){
     html='<p class="sub">'+escape(describe(r))+'</p><h3>'+R(a.applied?'applied':'unchanged')+'</h3>';
     if(a.changes?.length){
       html+='<table class="metrics"><thead><tr><th>'+R('check')+'</th><th>'+R('before')+'</th><th>'+R('after')+'</th></tr></thead><tbody>';
       for(const v of a.changes){
          const unit=v.unit==='개'?'':escape(v.unit);
          html+='<tr><td>'+escape(metricName(v.label))+'</td><td>'+fmt(v.before)+' '+unit+'</td><td>'+fmt(v.after)+' '+unit+'</td></tr>';
       }
       html+='</tbody></table>';
     }
     html+='<p class="note">'+R('vertices')+' '+fmt(a.moved)+' · '+R('shift')+' '+fmt(a.maxShiftMm)+' mm</p><p class="note">'+R('scope')+'</p>';
   }
   html+='<div class="reviewGuide"><h3>'+R('face')+'</h3><p class="sub">'+R('aboutFace')+'</p><h3>'+R('combined')+'</h3><p class="sub">'+R('aboutBody')+'</p></div><p class="note">'+R('local')+'</p>';
   modal(R(a?'metrics':'about'),html)
 }
 info.onclick=metrics;
 function reportMarkup(report){
   if(!report)return '';
   let html='<section id="received" data-no-i18n><div class="between"><h3>'+R('report')+'</h3><span class="tag">'+R('closed')+'</span></div><p>'+escape(report.summary)+'</p>';
   for(const f of report.findings){
     const level=['info','warning','critical'].includes(f.severity)?f.severity:'info';
     html+='<div class="finding"><strong><span class="level '+level+'">'+R(level)+'</span>'+escape(f.part)+'</strong><p>'+escape(f.observation)+'</p></div>'
   }
   return html+'</section>'
 }
 function statusOnly(){
   const a=state.active,p=state.pending;
   alert.hidden=!a&&!p.length;
   alert.textContent=a?R('connected'):p.length?R('request')+' '+p.length:'';
   launch.classList.toggle('paired',Boolean(a));
   if($('#reviewTimer')&&a)$('#reviewTimer').textContent=R('minutes',Math.ceil(a.expiresIn/60));
   if($('#requestTimer')&&p[0])$('#requestTimer').textContent=R('seconds',p[0].expiresIn);
 }

 function installConfigCopy(){
   const copyButton=$('#copyConfig'),how=copyButton.closest('details');
   const manual=$('#showConfig'),box=$('#manualConfig'),notice=$('#configNotice');
   const active=()=>how.open&&how.isConnected&&$('#modal').open;
   let generation=0;
   function clear(){
     ++generation;
     box.value='';box.hidden=true;
     notice.textContent='';manual.hidden=true;
     copyButton.disabled=false;copyButton.textContent=R('config')
   }
   how.addEventListener('toggle',()=>{if(!how.open)clear()});
   manual.onclick=()=>{
     if(!box.hidden){clear();return}
     load(true)
   };
   copyButton.onclick=()=>load(false);
   async function load(show){
     if(!active()||copyButton.disabled)return;
     clear();const request=generation;
     const current=()=>request===generation&&active();
     copyButton.disabled=true;
     try{
       const response=await req('mcp-config',{method:'POST',body:''});
       const config=await response.json();
       if(!current())return;
       const entry=config.mcpServers?.['gnm-studio'];
       if(!entry?.command||!entry.args?.[0]||entry.env?.GNM_STUDIO_PORT!==(location.port||'80'))throw Error();
       const json=JSON.stringify(config,null,2);
       const runtime=entry.command==='node'?' '+R('runtime'):'';
       if(show){
         box.value=json;box.hidden=false;manual.hidden=false;manual.textContent=R('hide');
         notice.textContent=R('select')+runtime;box.focus();box.select();
         return
       }
       try{
         await navigator.clipboard.writeText(json);
         if(current()){
           copyButton.textContent=R('copied');
           notice.textContent=R('paste')+runtime
         }
       }catch{
         if(current()){
           notice.textContent=R('blocked');manual.textContent=R('show');manual.hidden=false
         }
       }
     }catch{
       if(current())notice.textContent=R('missing')
     }finally{
       if(current())copyButton.disabled=false
     }
   }
 }


 function sig(){return JSON.stringify([state.pending.map(p=>p.code),state.active?.code,state.active?.id,state.active?.refresh,state.serial,reviewTarget()?.id,epoch()])}
 async function render(){
   if(locked)return;
   const old=++serial,stamp=epoch(),rec=reviewTarget(),a=state.active,p=state.pending,signature=sig();
   const report=ready(rec)?(await read('report/'+rec.id)).report:null;
   if(locked||serial!==old||signature!==sig()||!$('#reviewPanel'))return;
   let prompt=R('editPrompt');
   let html='<div id="reviewPanel" data-no-i18n><p class="sub" id="reviewTarget">'+escape(describe(rec))+'</p>';
   if(a){
     html+='<div class="reviewCard live"><div class="between"><strong>'+R('connected')+' · '+escape(a.code)+'</strong><span class="sub" id="reviewTimer"></span></div><p class="sub">'+R(a.id===rec?.id?'current':'other')+(a.sources?' · '+R('included'):'')+'. '+R('ending')+'</p><div class="actionRow"><button id="revoke" class="cancelDim">'+R('revoke')+'</button></div></div>';
     html+='<p class="note">'+R(a.edit?'editTab':'readTab')+(a.revision?' · '+R('edited',a.revision):'')+'</p>';
     if(a.refresh)html+='<p class="sub">'+R('previewing')+'</p><button class="cancelDim" id="retryViews" hidden>'+R('retryViews')+'</button>';
   }else if(p.length){
     html+='<div class="reviewCard"><div class="between"><strong>'+R('pending')+'</strong><span class="sub" id="requestTimer"></span></div><p class="sub">'+R('match')+'</p>';
     if(p.some(v=>v.edit))html+='<p class="note">'+R('editScope')+'</p>';
     for(const v of p){
       const disabled=!ready(rec)||busy()?'disabled':'',code=escape(v.code);
       html+='<div class="pairRow"><b>'+code+'</b><button class="quiet" data-decline="'+code+'">'+R('decline')+'</button>'
         +'<button class="'+(v.edit?'cancelDim':'primary')+'" data-grant="'+code+'" '+disabled+'>'+R('grant')+'</button>'
         +(v.edit?'<button class="primary" data-edit="1" data-grant="'+code+'" '+disabled+'>'+R('allowEdit')+'</button>':'')+'</div>'
     }
     html+='<label class="checkSources"><input type="checkbox" id="sendSources">'+R('sources')+'</label><p class="note">'+R('consent')+'</p></div>';
   }else{
     html+='<div class="reviewCard"><div class="reviewModes"><button id="editMode" aria-pressed="true">'+R('editTab')+'</button><button id="readMode" aria-pressed="false">'+R('readTab')+'</button></div><p class="sub" id="modeHelp">'+R('editHint')+'</p><div class="code" id="reviewPrompt">'+escape(prompt)+'</div><div class="actionRow"><button class="cancelDim" id="copyRequest">'+R('copy')+'</button></div></div>'
   }
   html+=reportMarkup(report);
   html+='<div id="reviewError" class="bad" role="alert"></div><details class="how"><summary>'+R('setup')+'</summary>'
     +'<p class="sub">'+R('instructions')+'</p><p class="note">'+R('private')+'</p>'
     +'<div class="configActions"><button type="button" id="copyConfig" class="cancelDim">'+R('config')+'</button>'
     +'<button type="button" id="showConfig" class="cancelDim" hidden>'+R('show')+'</button></div>'
     +'<p class="sub" id="configNotice" role="status"></p>'
     +'<textarea class="code" id="manualConfig" aria-label="'+escape(R('config'))+'" readonly hidden spellcheck="false" autocomplete="off" rows="10"></textarea>'
     +'<p class="note">'+R('caution')+'</p></details></div>';
   modal(R('review'),html);last=signature;statusOnly();
   const copy=(sel,value)=>bind(sel,async el=>{
     try{await navigator.clipboard.writeText(value());el.textContent=R('copied')}
     catch{const text=document.createRange();text.selectNodeContents(el.closest('.how,.reviewCard').querySelector('.code'));const selection=window.getSelection();selection.removeAllRanges();selection.addRange(text)}
   });
   installConfigCopy();copy('#copyRequest',()=>prompt);
   for(const mode of ['edit','read'])bind('#'+mode+'Mode',()=>{
     const edit=mode==='edit';
     prompt=R(edit?'editPrompt':'prompt');
     $('#reviewPrompt').textContent=prompt;$('#modeHelp').textContent=R(edit?'editHint':'how');
     $('#copyRequest').textContent=R('copy');
     $('#editMode').setAttribute('aria-pressed',String(edit));
     $('#readMode').setAttribute('aria-pressed',String(!edit));
   });
   bind('#retryViews',async()=>{failedView='';await poll(true)});

   bind('#revoke',async()=>{await ask('revoke',{});await poll(true)});
   for(const b of document.querySelectorAll('[data-decline]'))bind('[data-decline="'+b.dataset.decline+'"]',async()=>{await ask('decline',{code:b.dataset.decline});await poll(true)});
   for(const b of document.querySelectorAll('[data-grant]'))bind('[data-grant="'+b.dataset.grant+'"]'+(b.dataset.edit?'[data-edit]':':not([data-edit])'),async()=>{
      const sameTarget=()=>b.isConnected&&!busy()&&ready(rec)&&stamp===epoch()&&rec===reviewTarget();
      if(locked||!sameTarget())return;
      const sources=$('#sendSources').checked;
      locked=true;b.textContent=R('preparing');
      for(const btn of document.querySelectorAll('#reviewPanel button,#reviewPanel input'))btn.disabled=true;
      try{
        const images=await sheets(rec);
        if(!sameTarget()||!$('#reviewPanel'))throw Error(R('changedJob'));
        await ask('grant',{id:rec.id,sources,images,code:b.dataset.grant,edit:b.dataset.edit==='1'})
      }catch(e){locked=false;await poll(true);throw e}
      finally{locked=false}
      await poll(true)
   });
 }
 async function sheets(r){
    const temporary=document.createElement('div');
    temporary.style.cssText='position:fixed;width:450px;height:450px;left:0;top:0;opacity:0;pointer-events:none;';
    document.body.append(temporary);
    let viewport;
    try{
       viewport=createViewport(temporary);
       const load=async name=>viewport.load(await (await req('file/'+r.id+'/'+name+'.glb')).arrayBuffer(),r.mode,{preserveView:true});
       await load('model');
       const frames={};for(const m of ['clay','texture','wire'])frames[m]=viewport.capture(m);
       if(r.compare){await load('base');frames.before=viewport.capture('clay')}
       return frames;
    }finally{viewport?.dispose();temporary.remove()}
 }
 let rendering=false,failedView='';
 async function refreshCopy(a){
   if(rendering || !a?.refresh || a.id===failedView)return;
   const stamp=epoch(),rec=reviewTarget();
   if(!ready(rec)||(a.previous!==rec.id&&a.id!==rec.id))return;
   const sameTarget=()=>state.active?.id===a.id&&stamp===epoch()&&rec===reviewTarget();
   rendering=true;
   try{
     const version=await (await req('jobs/'+a.id)).json();
     if(!sameTarget()||version.id!==a.id)return;
     const images=await sheets(version);
     if(!sameTarget())return;
     await ask('refresh',{id:a.id,revision:a.revision,images});
     if(sameTarget())await showRevision(version,a.previous);
     state=await read('status');statusOnly();
     if($('#reviewPanel'))await render()
   }catch(e){
     if(state.active?.id===a.id){
       failedView=a.id;
       if($('#retryViews'))$('#retryViews').hidden=false;
       fail(e)
     }
   }finally{rendering=false}
 }
 async function poll(force=false){
   if((spinning&&!force)||locked||(!force&&document.hidden&&!state.active?.edit))return;
   spinning=true;
   try{
     const previous=state.serial;state=await read('status');statusOnly();
     if($('#reviewPanel')&&(force||last!==sig()))await render();
     else if(!first&&previous<state.serial)toast(R('received'));
     first=false;
     if(state.active?.refresh){
       if(failedView===state.active.id&&$('#retryViews'))$('#retryViews').hidden=false;
       await refreshCopy(state.active)
     }
   }catch(e){if(force)fail(e)}
   finally{spinning=false}
 }
 launch.onclick=async()=>{modal(R('review'),'<div id="reviewPanel"><p class="sub">'+R('checking')+'</p><div id="reviewError" class="bad"></div></div>');await poll(true)};
 window.addEventListener('gnm:language',()=>{statusOnly();update()});
 setInterval(()=>poll(),2200);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()});
 poll();update();return {update};
}
