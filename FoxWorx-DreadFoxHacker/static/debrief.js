/* FOXWORX — contract debrief: everything every tool found on the selected contract, combined.
   Read-only viewer over /api/engagements/{id}/debrief. Parsed tool output is never a verified finding. */
const $=id=>document.getElementById(id);
const text=(tag,value='',cls='')=>{const el=document.createElement(tag);el.textContent=value;if(cls)el.className=cls;return el;};
const stars=n=>'★'.repeat(Math.max(1,Math.min(5,n-1)));

const PHASE_ICON={done:'✓',partial:'◐',todo:'○'};
// The campaign: the stages of a bounty engagement, where this contract is, and the next moves with one button each.
export function renderCampaign(box,c,{onStart,compact=false}={}){
  box.replaceChildren();if(!c)return;
  const steps=text('ol','','campaign-steps');
  for(const p of c.phases){
    const li=text('li','',`campaign-step ${p.status.split(' ').map(s=>'is-'+s).join(' ')}`);
    li.title=`${p.aim} ${p.detail}`;
    li.append(text('span',p.status.includes('current')?'➤':PHASE_ICON[p.status.split(' ')[0]]||'○','campaign-step-icon'),text('span',p.label,'campaign-step-label'));
    if(!compact)li.append(text('small',p.detail,'campaign-step-detail'));
    steps.append(li);
  }
  box.append(steps,text('p',c.headline,'campaign-headline'));
  if(c.running_run){box.append(text('p','Next moves appear here when the running hunt finishes.','hint'));return;}
  if(!c.options.length){box.append(text('p','No suggestions right now. Run tools or a hunt on this contract and the campaign updates.','hint'));return;}
  if(compact)box.append(text('strong','What the Fox can do next:','campaign-next-label'));
  const list=text('div','',compact?'campaign-options compact':'campaign-options');
  for(const o of c.options){
    const card=text('div','',`campaign-option kind-${o.kind}`);
    card.append(text('div',o.title,'campaign-option-title'));
    if(!compact)card.append(text('p',o.why,'hint'));
    const tags=[o.kind==='hunt'?`🐇 hunt · ${o.noise}`:'💬 plan with the Fox',o.kind==='hunt'?(o.target==='*'?'whole scope':o.target):'',o.continue_from?'carries the last hunt\'s leads':''].filter(Boolean);
    card.append(text('div',tags.join(' · '),'debrief-host'));
    const b=text('button',o.kind==='hunt'?'▶ Set up this hunt':'💬 Plan it with the Fox',o.kind==='hunt'?'primary':'');b.type='button';
    b.title=o.kind==='hunt'?'Fills in the Hunt form. You still check the budget, tick authorization and press run.':'Asks the Fox in chat. Nothing runs.';
    b.onclick=()=>onStart?.(o);card.append(b);list.append(card);
  }
  box.append(list);
  if(!compact)box.append(text('p',c.note,'hint'));
}

export function createDebrief({api,toast,onJob,onHunt,askFox,onOption}){
  let eng='',data=null,busy=false;
  function evidence(list){
    const row=text('div','','debrief-evidence');
    for(const e of list||[]){
      const label=e.manual?`${e.tool||'job'} (your job)`:`#${e.step} ${e.tool||''}${e.lead_id?' · '+e.lead_id:''}`;
      const b=text('button',label,'tiny');b.type='button';b.title=e.hunt?`Hunt: ${e.hunt}`:'Manual job';
      if(e.job_id)b.onclick=()=>onJob(e.job_id);else b.disabled=true;
      row.append(b);
    }
    return row;
  }
  function render(){
    const t=data.totals;
    $('debrief-totals').replaceChildren(...[[t.hosts,'hosts'],[t.leads,'leads'],[t.highlights,'worth a look'],[t.tools,'tools'],[t.hunts,'hunts'],[t.jobs,'tool runs']]
      .map(([n,l])=>{const d=text('div','','debrief-stat');d.append(text('strong',String(n)),text('small',l));return d;}));
    const hl=$('debrief-highlights');hl.replaceChildren();
    if(!data.highlights.length)hl.append(text('p','Nothing stands out yet. Run a hunt or a few tools on this contract.','hint'));
    for(const h of data.highlights){
      const item=text('div','',`debrief-item score-${Math.min(h.score,6)}`);
      const head=text('div','','debrief-item-head');head.append(text('span',stars(h.score),'debrief-stars'),text('strong',h.title));
      item.append(head,text('div',h.host,'debrief-host'),text('p',h.why,'hint'),evidence(h.evidence));hl.append(item);
    }
    renderCampaign($('debrief-campaign'),data.campaign,{onStart:onOption});
    tools();workflow();report();
    hosts();
    $('debrief-notice').textContent=data.notice;
  }
  function hosts(){
    const q=$('debrief-filter').value.trim().toLowerCase(),box=$('debrief-hosts');box.replaceChildren();
    const list=data.hosts.filter(h=>!q||JSON.stringify(h).toLowerCase().includes(q));
    if(!list.length)box.append(text('p',q?'No host matches that filter.':'No hosts found yet.','hint'));
    for(const h of list.slice(0,150)){
      const d=document.createElement('details');d.className='debrief-hostcard';
      d.append(text('summary',`${h.score>=3?'⭐ ':''}${h.host} · ${h.leads} lead${h.leads===1?'':'s'} · ${h.tools.join(', ')||'—'}${h.hunts>1?` · ${h.hunts} hunts`:''}`));
      for(const [label,key] of [['Open ports','ports'],['HTTP','http'],['DNS','dns'],['Endpoints','endpoints'],['Failed requests','failed'],['Other','other']]){
        if(!(h[key]||[]).length)continue;
        const row=text('div','','debrief-row');row.append(text('span',label,'debrief-label'));
        const ul=document.createElement('ul');for(const v of h[key])ul.append(text('li',v));row.append(ul);d.append(row);
      }
      box.append(d);
    }
  }
  const SECTIONS=[['overview','Overview'],['findings','What was found'],['tools','Tools and what they found'],['workflow','How it worked'],['next_steps','What to do next']];
  function linked(value){
    // Turn job ids the Fox cites (8+ hex characters) into buttons that open that job.
    const frag=document.createDocumentFragment(),ids=data.job_ids||[];
    let last=0;
    for(const m of value.matchAll(/\b[0-9a-f]{8,24}\b/g)){
      const id=ids.find(x=>x.startsWith(m[0]));if(!id)continue;
      frag.append(value.slice(last,m.index));
      const b=text('button',m[0].slice(0,8),'tiny debrief-joblink');b.type='button';b.title='Open job '+id;b.onclick=()=>onJob(id);frag.append(b);
      last=m.index+m[0].length;
    }
    frag.append(value.slice(last));return frag;
  }
  function report(){
    const box=$('debrief-report'),r=data.report;box.replaceChildren();
    $('debrief-copy').hidden=!r;$('debrief-write').textContent=r?'↻ Rewrite the debrief':'✍ Have the Fox write the full debrief';
    if(!r){box.append(text('p','No written debrief yet. The Fox can write one from everything below: what it found, which tools it used and what each produced, the methods and workflow it followed, and what to do next. It uses your selected AI model once.','hint'));return;}
    const newer=(data.totals.jobs-(r.basis?.jobs||0))+(data.totals.hunts-(r.basis?.hunts||0));
    box.append(text('p',`Written ${new Date(r.written_at).toLocaleString()} by ${r.provider}/${r.model}${newer>0?` · ${newer} newer run${newer===1?'':'s'} since; rewrite to include them`:''}`,'hint'));
    for(const [k,label] of SECTIONS){
      if(!r.sections?.[k])continue;
      const sec=text('section','','debrief-report-section');sec.append(text('h4',label));
      const body=text('div','','debrief-report-text');body.append(linked(r.sections[k]));sec.append(body);box.append(sec);
    }
  }
  function markdown(){
    const r=data.report;if(!r)return '';
    return [`# Debrief`,`_Written ${r.written_at} by ${r.provider}/${r.model}. Parsed tool output; verify before reporting._`,
      ...SECTIONS.filter(([k])=>r.sections?.[k]).map(([k,l])=>`## ${l}\n\n${r.sections[k]}`)].join('\n\n');
  }
  function tools(){
    const box=$('debrief-tools');box.replaceChildren();
    if(!data.tools.length)box.append(text('p','No tools have run on this contract yet.','hint'));
    for(const t of data.tools){
      const item=text('div','','debrief-item');
      const head=text('div','','debrief-item-head');head.append(text('strong',t.tool),text('span',t.method,'debrief-host'));item.append(head);
      const runs=[`${t.runs} run${t.runs===1?'':'s'}`,t.failed?`${t.failed} failed`:'',t.blocked?`${t.blocked} blocked`:'',t.empty_runs?`${t.empty_runs} found nothing`:''].filter(Boolean).join(' · ');
      const kinds=Object.entries(t.lead_kinds).map(([k,n])=>`${n} ${k.replace('-',' ')}${n===1?'':'s'}`).join(', ');
      item.append(text('div',runs+(t.leads?` · found ${t.leads} lead${t.leads===1?'':'s'} on ${t.hosts} host${t.hosts===1?'':'s'}${kinds?' ('+kinds+')':''}`:''),'debrief-host'));
      if(t.examples.length){const ul=document.createElement('ul');for(const e of t.examples)ul.append(text('li',e));item.append(ul);}
      if(t.blocked_reasons.length)item.append(text('p','Blocked: '+t.blocked_reasons.join('; '),'hint'));
      if(t.steps.length)item.append(text('div','Hunt steps: #'+t.steps.slice(0,20).join(', #')+(t.steps.length>20?' …':''),'debrief-host'));
      box.append(item);
    }
  }
  function workflow(){
    const box=$('debrief-hunts');box.replaceChildren();
    if(!data.workflow.length)box.append(text('p','No hunts or tool runs on this contract yet.','hint'));
    for(const w of data.workflow){
      const card=text('div','','debrief-hunt');
      const when=w.created?new Date(w.created).toLocaleString([], {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):'';
      card.append(text('h4',(w.run_id?'🐇 ':'⌨ ')+w.objective.slice(0,160)));
      card.append(text('div',[when,w.status,w.target,w.decisions!=null?`${w.decisions} decisions`:'',w.minutes!=null?`${w.minutes} min`:'',`${w.leads} leads`,w.chained_steps?`${w.chained_steps} steps built on earlier results${w.inferred_chain?' (links inferred from saved logs)':''}`:'',w.model].filter(Boolean).join(' · '),'debrief-host'));
      if(w.summary)card.append(text('p','Concluded: '+w.summary));
      if(w.methods.length){
        const chips=text('div','','debrief-methods');
        for(const m of w.methods)chips.append(text('span',`${m.method}: ${m.steps} step${m.steps===1?'':'s'}${m.leads?`, ${m.leads} leads`:''}${m.failed?`, ${m.failed} failed`:''}${m.blocked?`, ${m.blocked} blocked`:''}${m.tools.length?' · '+m.tools.join(', '):''}`,'debrief-chip'));
        card.append(chips);
      }
      const ol=document.createElement('ol');ol.className='debrief-stages';
      for(const s of w.stages){
        const li=document.createElement('li');
        li.append(text('div',`${s.range} · ${s.branch} — ${s.methods.join(', ')}`,'debrief-stage-head'));
        if(s.goal)li.append(text('div','Aim: '+s.goal,'hint'));
        if(s.built_on.length)li.append(text('div','↳ Led here by: '+s.built_on.join('; '),'debrief-stage-chain'));
        const counts=[`${s.runs} run${s.runs===1?'':'s'}`,s.failed?`${s.failed} failed`:'',s.blocked?`${s.blocked} blocked`:'',`${s.leads} lead${s.leads===1?'':'s'}`].filter(Boolean).join(' · ');
        li.append(text('div',`${counts} · ${s.tools.join(', ')||'no tool recorded'}`,'debrief-host'));
        if(s.examples.length)li.append(text('div','→ Found: '+s.examples.join('; '),'debrief-stage-found'));
        li.append(evidence((s.job_ids||[]).slice(0,6).map(id=>({job_id:id,tool:'job '+id.slice(0,8),manual:true}))));
        ol.append(li);
      }
      card.append(ol);
      if(w.blocked.length)card.append(text('p',`Guardrail blocks (${w.blocked.length}): `+w.blocked.slice(0,6).map(b=>`#${b.step} ${b.reason}`).join('; '),'hint'));
      if(w.research.length)card.append(text('p','Research: '+w.research.join('; '),'hint'));
      if(w.next_steps)card.append(text('p','Next: '+w.next_steps,'hint'));
      if(w.run_id){const b=text('button','Open this hunt →','tiny');b.type='button';b.onclick=()=>onHunt(w.run_id);card.append(b);}
      box.append(card);
    }
  }
  async function writeReport(){
    if(!eng)return;const b=$('debrief-write');b.disabled=true;const was=b.textContent;b.textContent='The Fox is writing… (up to a minute)';
    try{await api(`/api/engagements/${encodeURIComponent(eng)}/debrief/report`,'POST',{});await refresh(eng);toast('Debrief written.');}
    catch(e){toast(e.message);b.textContent=was;}
    finally{b.disabled=false;}
  }
  async function refresh(id){
    if(!id||busy)return;eng=id;busy=true;
    $('debrief-updated').textContent='Combining every tool run…';
    try{const r=await api(`/api/engagements/${encodeURIComponent(id)}/debrief`);if(id!==eng)return;data=r;render();$('debrief-updated').textContent='Updated '+new Date().toLocaleTimeString();}
    catch(e){$('debrief-updated').textContent='Debrief unavailable: '+e.message;toast(e.message);}
    finally{busy=false;}
  }
  function setEngagement(id){eng=id;data=null;for(const k of ['debrief-campaign','debrief-totals','debrief-highlights','debrief-hunts','debrief-hosts','debrief-tools','debrief-report'])$(k).replaceChildren();}
  $('debrief-refresh').onclick=()=>refresh(eng);
  $('debrief-filter').addEventListener('input',()=>{if(data)hosts();});
  $('debrief-ask').onclick=()=>askFox();
  $('debrief-write').onclick=()=>writeReport();
  $('debrief-copy').onclick=async()=>{try{await navigator.clipboard.writeText(markdown());toast('Debrief copied as Markdown.');}catch{toast('Copy was blocked by the browser.');}};
  return {refresh,setEngagement};
}
