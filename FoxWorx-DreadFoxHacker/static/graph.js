/* FOXWORX v3.0 — investigation graph. Entirely local, read-only viewer.
   Source of truth is the authenticated, engagement-scoped graph API.
   Draws a scalable SVG; no third-party scripts or network CDNs. */
const NS='http://www.w3.org/2000/svg';
const $=id=>document.getElementById(id);
const svg=(tag,attributes={})=>{const el=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attributes))el.setAttribute(k,String(v));return el;};
const text=(tag,value,cls='')=>{const el=document.createElement(tag);el.textContent=value;if(cls)el.className=cls;return el;};
const trim=(v,n=42)=>String(v||'').length>n?String(v).slice(0,n-1)+'…':String(v||'');
const palette={engagement:'#ffb66d',run:'#b69bfd',job:'#6cd5b0',step:'#f5af6d',observation:'#7eb6f5',asset:'#e6b86b',finding:'#7eb6f5'};
const statuses={succeeded:'#6dd4ad',solved:'#6dd4ad',running:'#ffc078',queued:'#ffc078',failed:'#f88798',blocked:'#f88798',stopped:'#a6b4ca',observed:'#7eb6f5',found:'#7eb6f5',confirmed:'#ffd36e'};
const nodeDims={w:226,h:78};
const edgeStyle={retry:{stroke:'#ef9b67',width:2.6},'led-to':{stroke:'#6dd4ad',width:2.4},found:{stroke:'#7eb6f5',width:1.8},
  confirmed:{stroke:'#ffd36e',width:1.8},connects:{stroke:'#ffd36e',width:2,dash:'6 5'}};
const kindLabel=n=>({engagement:'ENGAGEMENT',run:'RABBIT HOLE',asset:'APPROVED TARGET',observation:'PARSED OUTPUT',
  finding:'LEAD'+(n.status==='confirmed'?' · CONFIRMED':''),job:'TOOL',step:'AGENT STEP'})[n.kind]+((n.kind==='job'||n.kind==='step'||n.kind==='finding')&&n.branch?' · '+n.branch.toUpperCase():'');
function download(name,data,type){const blob=new Blob([data],{type});const url=URL.createObjectURL(blob);try{const a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();}finally{setTimeout(()=>URL.revokeObjectURL(url),4000);}}

export function createInvestigationGraph({api,onJob,toast}){
  let data=null,selected='',projection=[],edges=[],view='execution',scale=.82,x=25,y=38,refreshing=false;
  let lastEng='',drag=null,positions=new Map();
  const canvas=$('graph-canvas'),world=svg('g',{'id':'graph-world'});
  const viewportWidth=()=>window.innerWidth<=650?500:1200;
  const resizeViewport=()=>canvas.setAttribute('viewBox',`0 0 ${viewportWidth()} 620`);
  canvas.append(world);
  const name=()=>`foxworx-graph-${lastEng?.slice(0,8)||'engagement'}`;
  function mode(){return $('graph-mode').value;}
  function filtered(){
    if(!data)return {nodes:[],edges:[]};
    const query=$('graph-filter').value.toLowerCase().trim(),status=$('graph-status').value;
    const days=Number($('graph-days').value),dateCut=days>0?Date.now()-days*86400000:0;
    const candidates=data.nodes.filter(n=>{
      if(mode()==='execution'&&['observation','asset'].includes(n.kind))return false;
      if(mode()==='investigation'&&n.kind==='step')return false;
      if(query&&!`${n.label} ${n.tool||''} ${n.origin||''} ${n.status||''} ${n.branch||''} ${n.host||''} ${n.result||''}`.toLowerCase().includes(query))return false;
      if(status&&n.status!==status)return false;
      if(dateCut&&n.kind!=='engagement'&&n.created&&Date.parse(n.created)<dateCut)return false;
      return true;
    });
    // Keep a bounded render even if a node has hundreds of recorded jobs.
    const root=data.nodes.find(n=>n.kind==='engagement');
    const visible=candidates.filter(n=>n.kind!=='engagement').slice(-140);
    if(root&&(!query&&!status||candidates.includes(root)))visible.unshift(root);
    const ids=new Set(visible.map(n=>n.id));
    return {nodes:visible,edges:data.edges.filter(e=>ids.has(e.source)&&ids.has(e.target))};
  }
  function transform(){world.setAttribute('transform',`translate(${x} ${y}) scale(${scale})`);$('graph-zoom-label').textContent=Math.round(scale*100)+'%';}
  function setScale(next){const old=scale;scale=Math.min(2.4,Math.max(.28,next));x=viewportWidth()/2-(viewportWidth()/2-x)*scale/old;y=280-(280-y)*scale/old;transform();}
  function layout(nodes,links){
    // Evidence chains read left to right: a tool, the leads it found, the tool each lead fed, and so on.
    // Column = longest path from the engagement; "same host" connections do not push nodes deeper.
    const base={engagement:0,run:1,asset:1,step:2,job:2,observation:3,finding:3};
    const depth=new Map(nodes.map(n=>[n.id,base[n.kind]??2]));
    const flow=links.filter(e=>e.kind!=='connects');
    for(let i=0;i<60;i++){let changed=false;for(const e of flow){const a=depth.get(e.source),b=depth.get(e.target);
      if(a!==undefined&&b!==undefined&&b<a+1&&a+1<=40){depth.set(e.target,a+1);changed=true;}}if(!changed)break;}
    positions=new Map();const rows={};
    for(const n of nodes){const d=depth.get(n.id);const idx=rows[d]||0;rows[d]=idx+1;positions.set(n.id,{x:d*(nodeDims.w+64)+25,y:idx*(nodeDims.h+24)+42});}
    return Math.max(600,Math.max(1,...Object.values(rows))*(nodeDims.h+24)+120);
  }
  function render(){
    if(!data)return;
    resizeViewport();
    const choice=filtered();projection=choice.nodes;edges=choice.edges;
    $('graph-total').textContent=`${data.nodes.filter(n=>n.kind==='job').length} jobs · ${data.nodes.filter(n=>n.kind==='run').length} runs · ${data.nodes.filter(n=>n.kind==='observation').length} parsed observations`;
    $('graph-visible').textContent=`${projection.length} shown${data.truncated?' · history capped':''} · ${edges.length} links`;
    const height=layout(projection,edges);world.replaceChildren();
    const defs=svg('defs'),marker=svg('marker',{id:'fox-graph-arrow',markerWidth:9,markerHeight:9,refX:7,refY:4,orient:'auto'});
    marker.append(svg('path',{d:'M0 0 L8 4 L0 8 Z',fill:'#6c829e'}));defs.append(marker);world.append(defs);
    for(const edge of edges){
      const a=positions.get(edge.source),b=positions.get(edge.target);if(!a||!b)continue;
      let d;
      if(b.x<=a.x+10){ // same column (e.g. two leads about one host): loop out to the right
        const sx=a.x+nodeDims.w,sy=a.y+nodeDims.h/2,ex=b.x+nodeDims.w,ey=b.y+nodeDims.h/2,bulge=46+Math.min(90,Math.abs(ey-sy)/6);
        d=`M ${sx} ${sy} C ${sx+bulge} ${sy} ${ex+bulge} ${ey} ${ex} ${ey}`;
      }else{
        const startX=a.x+nodeDims.w,startY=a.y+nodeDims.h/2,endX=b.x,endY=b.y+nodeDims.h/2;
        const dx=Math.max(28,(endX-startX)*.52);
        d=`M ${startX} ${startY} C ${startX+dx} ${startY} ${endX-dx} ${endY} ${endX} ${endY}`;
      }
      const style=edgeStyle[edge.kind]||{stroke:'#617d9a',width:1.7};
      const path=svg('path',{d,fill:'none',stroke:style.stroke,'stroke-width':style.width,'stroke-opacity':'.82',
        ...(style.dash?{'stroke-dasharray':style.dash}:{'marker-end':'url(#fox-graph-arrow)'})});
      const title=svg('title');title.textContent=edge.label||edge.kind;path.append(title);
      world.append(path);
    }
    for(const node of projection){
      const pos=positions.get(node.id),g=svg('g',{transform:`translate(${pos.x} ${pos.y})`,
        tabindex:0,role:'button','aria-label':`${node.kind}: ${node.label}, ${node.status}`,
        'class':'fox-graph-node'+(node.id===selected?' picked':'')});
      const color=statuses[node.status]||palette[node.kind]||'#98a9ba';
      g.append(svg('rect',{width:nodeDims.w,height:nodeDims.h,rx:11,fill:'#1b2636',stroke:node.id===selected?'#ffe1a6':color,'stroke-width':node.id===selected?2.5:1.4}));
      g.append(svg('rect',{width:4,height:nodeDims.h,rx:2,fill:color}));
      const kind=svg('text',{x:15,y:19,fill:'#a6b8d1','font-size':11,'font-family':'system-ui, sans-serif'});
      kind.textContent=trim((node.step_number?`#${node.step_number} `:'')+kindLabel(node),34);g.append(kind);
      const label=svg('text',{x:15,y:40,fill:'#f2f5ff','font-weight':650,'font-size':node.kind==='finding'?12:14,'font-family':'system-ui, sans-serif'});
      label.textContent=trim(node.label,node.kind==='finding'?30:26);g.append(label);
      // What the tool actually found, not just that it exited 0.
      const line=node.result?node.result:node.kind==='finding'?`${node.status==='confirmed'?'seen by steps '+node.found_by.join(', '):'from '+(node.tool||'a tool')}${node.led_to?.length?' → fed #'+node.led_to.join(', #'):' · open lead'}`:`${node.status||''} · ${node.tool||node.origin||''}`;
      const state=svg('text',{x:15,y:58,fill:color,'font-size':10,'font-family':'system-ui, sans-serif'});
      state.textContent=trim(line,40);g.append(state);
      if(node.result){const st=svg('text',{x:15,y:71,fill:'#8fa3bd','font-size':9.5,'font-family':'system-ui, sans-serif'});st.textContent=trim(`${node.status} · ${node.tool||''}${node.follows?.length?' · builds on '+node.follows.join(', '):''}`,44);g.append(st);}
      const tip=svg('title');tip.textContent=[node.label,node.result].filter(Boolean).join('\n');g.append(tip);
      g.addEventListener('click',()=>choose(node.id));g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose(node.id);}});
      world.append(g);
    }
    $('graph-empty').hidden=projection.length>1;
    const list=$('graph-node-list');list.replaceChildren();
    for(const node of projection){
      if(node.kind==='engagement')continue;
      const b=text('button',`${node.kind==='observation'||node.kind==='finding'?'◇':node.kind==='run'?'◈':'⬢'} ${trim(node.label,38)} · ${node.result?trim(node.result,46):node.status}`,'graph-list-item');
      b.type='button';b.classList.toggle('active',node.id===selected);b.onclick=()=>choose(node.id);list.append(b);
    }
    if(selected&&!projection.some(n=>n.id===selected))selected='';
    inspector();transform();
  }
  function choose(id){selected=id;render();}
  function inspector(){
    const target=$('graph-inspector'),node=data?.nodes.find(n=>n.id===selected);
    target.replaceChildren();
    if(!node){target.append(text('p','Select a graph node to inspect its recorded status, provenance, evidence and annotations.','hint'));return;}
    target.append(text('h3',node.label),text('p',`${node.kind.toUpperCase()}  ·  ${node.status}  ·  ${node.origin||'local'}`,'graph-subtitle'));
    const steps=list=>(list||[]).map(n=>'#'+n).join(', ');
    const fields=[['Result',node.result],['Branch',node.branch],['Builds on leads',(node.follows||[]).join(', ')],['Leads found',(node.findings||[]).join(', ')],
      ['Confirmed earlier leads',(node.confirmed||[]).join(', ')],['Host',node.host],['Found by step',steps(node.found_by)],['Fed into step',steps(node.led_to)],
      ['Recorded',node.created],['Tool',node.tool],['Exit code',node.returncode],['Ended',node.ended],['Confidence',node.confidence],['Source',node.description],['Evidence',node.evidence]];
    const dl=text('dl','','graph-metadata');for(const [k,v] of fields){if(v===undefined||v===null||v==='')continue;dl.append(text('dt',k),text('dd',String(v)));}target.append(dl);
    if(node.kind==='finding'){
      const links=(data.edges||[]).filter(e=>e.kind==='connects'&&(e.source===node.id||e.target===node.id));
      if(links.length)target.append(text('p',`Connected evidence: ${links[0].label}. Other branches found evidence about the same host.`,'hint'));
    }
    if(node.kind==='observation'||node.kind==='finding')target.append(text('p','Parsed output is NOT a verified security finding. Confirm independently before reporting.','graph-warning'));
    if(node.job_id||node.evidence_job_id){const button=text('button','Open recorded job & output','primary');button.onclick=()=>onJob(node.job_id||node.evidence_job_id);target.append(button);}
    if(node.run_id){const runbutton=text('button','Show Rabbit Hole run');runbutton.onclick=()=>toast('Select Rabbit Hole in the AI sidebar for the live run and conclusion.');target.append(runbutton);}
    const label=text('label','Private annotation (saved on this node)');label.htmlFor='graph-note-text';target.append(label);
    const textarea=document.createElement('textarea');textarea.id='graph-note-text';textarea.maxLength=1200;textarea.rows=3;textarea.value=node.note||'';textarea.placeholder='Record a verified interpretation or follow-up action…';target.append(textarea);
    const save=text('button','Save annotation');save.onclick=async()=>{save.disabled=true;try{const v=await api(`/api/engagements/${encodeURIComponent(lastEng)}/graph/notes`,'PUT',{node_id:node.id,note:textarea.value});node.note=v.note;toast('Annotation saved.');}catch(e){toast(e.message);}finally{save.disabled=false;}};target.append(save);
  }
  async function refresh(eng){
    if(!eng||refreshing)return;
    refreshing=true;try{const response=await api(`/api/engagements/${encodeURIComponent(eng)}/graph`);if(eng!==lastEng)return;data=response;render();$('graph-updated').textContent='Updated '+new Date().toLocaleTimeString();}catch(e){$('graph-updated').textContent='Graph unavailable: '+e.message;toast(e.message);}finally{refreshing=false;}
  }
  function setEngagement(eng){lastEng=eng;data=null;selected='';scale=.82;x=25;y=38;world.replaceChildren();$('graph-total').textContent='Loading engagement history…';$('graph-inspector').replaceChildren(text('p','Select an operation on the map.','hint'));}
  for(const id of ['graph-mode','graph-status','graph-days'])$(id).addEventListener('change',render);
  $('graph-filter').addEventListener('input',render);
  $('graph-refresh').addEventListener('click',()=>refresh(lastEng));
  $('graph-zoom-in').addEventListener('click',()=>setScale(scale*1.25));
  $('graph-zoom-out').addEventListener('click',()=>setScale(scale/1.25));
  $('graph-fit').addEventListener('click',()=>{scale=.82;x=25;y=38;transform();});
  canvas.addEventListener('wheel',e=>{e.preventDefault();setScale(scale*(e.deltaY<0?1.13:.885));},{passive:false});
  canvas.addEventListener('pointerdown',e=>{if(e.target.closest('.fox-graph-node'))return;drag={px:e.clientX,py:e.clientY,x,y};canvas.setPointerCapture(e.pointerId);});
  canvas.addEventListener('pointermove',e=>{if(!drag)return;const r=canvas.getBoundingClientRect();x=drag.x+(e.clientX-drag.px)*viewportWidth()/r.width;y=drag.y+(e.clientY-drag.py)*620/r.height;transform();});
  canvas.addEventListener('pointerup',()=>{drag=null;});canvas.addEventListener('pointercancel',()=>{drag=null;});
  $('graph-export-json').addEventListener('click',()=>{if(data)download(name()+'.json',JSON.stringify({...data,visible_node_ids:projection.map(n=>n.id)},null,2),'application/json');});
  function exportedSVG(){const clone=canvas.cloneNode(true);clone.setAttribute('xmlns',NS);clone.setAttribute('width',String(viewportWidth()));clone.setAttribute('height','620');clone.setAttribute('viewBox',`0 0 ${viewportWidth()} 620`);clone.setAttribute('style','background:#111c2b');return new XMLSerializer().serializeToString(clone);}
  $('graph-export-svg').addEventListener('click',()=>{if(data)download(name()+'.svg',exportedSVG(),'image/svg+xml');});
  $('graph-export-png').addEventListener('click',()=>{if(!data)return;const image=new Image();image.onload=()=>{const c=document.createElement('canvas');c.width=1800;c.height=930;const ctx=c.getContext('2d');ctx.fillStyle='#111c2b';ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(image,0,0,c.width,c.height);c.toBlob(b=>{if(b)download(name()+'.png',b,'image/png');else toast('PNG export was unavailable; use SVG.');});};image.onerror=()=>toast('PNG renderer unavailable; use SVG.');image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(exportedSVG());});
  window.addEventListener('resize',()=>{resizeViewport();transform();});
  return {refresh,setEngagement,render};
}
