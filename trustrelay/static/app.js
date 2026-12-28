const $=s=>document.querySelector(s);
const esc=x=>String(x??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
const money=n=>'₹'+Number(n??0).toLocaleString('en-IN');
const pct=n=>Math.round(Number(n??0)*100)+'%';
const displayTrust=a=>a?.evidence?pct(a.estimate):'Unrated';
const preview=document.body.dataset.mode==='preview';
const defaults={quantity:100,budget:9000,deadline_days:5,min_quality:85,mode:'deterministic'};
const active=s=>['queued','running','discovering','executing','validating'].includes(s);
let state=null,room=null,roomPrior=null,expandedThread=false,form={...defaults},adapter=null,busy=false,refreshing=false,recallReport=null,attackReports={},previewLaunch=false,token=sessionStorage.getItem('operator-token')||'';
let recallDraft={source_id:'fern',new_price:99},recallRunId=null,filter={search:'',skill:'all'},lastSignature='',dialogTrigger=null;
const agent=id=>state?.agents?.find(a=>a.id===id);
const name=id=>agent(id)?.name||(id==='operator'||!id?'You':id);
const role={coordinate:'Coordinator',extract:'Research specialist',audit:'Independent verifier'};
const permissions={coordinate:['recommendation'],extract:['quote'],audit:['audit']};
const labels={queued:'Queued',running:'In progress',discovering:'Finding agents',executing:'Gathering evidence',validating:'Verifying result',verified:'Verified',failed:'Failed',cancelled:'Stopped',rejected:'Rejected',superseded:'Superseded',pending:'Pending verification'};
const pill=s=>'<span class="pill '+(active(s)?'active':esc(s))+'">'+esc(labels[s]||s)+'</span>';
const avatar=(a,large=false)=>'<span class="avatar '+esc(a?.enabled===0?'restricted':a?.skill||'coordinate')+(large?' large':'')+'" aria-hidden="true">'+esc((a?.name||'You').slice(0,1).toUpperCase())+'</span>';
const toDate=x=>{try{return new Date(x).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});}catch{return ''}};
const details=(obj,label='Technical details')=>'<details><summary>'+esc(label)+'</summary><pre>'+esc(JSON.stringify(obj,null,2))+'</pre></details>';
const view=()=>{const hash=location.hash.slice(1)||'network';const [page,id]=hash.split('/');return {page:['network','agents','tasks','safety'].includes(page)?page:'network',id:id||null}};
function nav(page,id){let hash='#'+page+(id?'/'+id:'');if(location.hash!==hash)location.hash=hash;else route();}
const btn=(label,attrs='',variant='')=>'<button class="btn '+variant+'" '+attrs+'>'+esc(label)+'</button>';
const disabled=()=>state?.paused||busy;
const empty=(title,desc,action='')=>'<div class="empty"><h3>'+esc(title)+'</h3><p>'+esc(desc)+'</p>'+action+'</div>';
function showNotice(message='',good=false){$('#notice').innerHTML=message?'<div class="notice '+(good?'good':'')+'">'+esc(message)+'</div>':''}
async function api(path,method='GET',data){
 if(preview)return adapter.previewApi(path,method,data);
 const req=()=>fetch('/api/'+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},...(data!==undefined?{body:JSON.stringify(data)}:{})});
 let r=await req();
 if(r.status===401){const v=prompt('Enter your local operator token');if(v){token=v;sessionStorage.setItem('operator-token',v);r=await req()}}
 if(!r.ok){let e;try{e=(await r.json()).detail}catch{}throw Error(typeof e==='string'?e:JSON.stringify(e||('Request failed ('+r.status+')')))}
 return r.json();
}
function chrome(){
 $('#network-control').classList.toggle('paused',!!state?.paused);$('#network-state').textContent=state?.paused?'Network paused':'Network online';
 $('#network-control').setAttribute('aria-label',state?.paused?'Resume network':'Pause network and stop active tasks');
 $('#network-control .control-glyph').textContent=state?.paused?'▷':'Ⅱ';
 $('#provider-status').textContent=preview?'Browser-local preview':state?.providers?.length?'Configured models: '+state.providers.join(' · '):'Offline execution · no API keys configured';
 const page=view().page;document.querySelectorAll('nav a').forEach(a=>{if(a.dataset.page===page)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});
}
function setView(html){$('#view').innerHTML=html;chrome()}
function person(a,selected=false){
 return '<button class="space-agent '+esc(a.skill)+(selected?' selected':'')+'" data-agent="'+esc(a.id)+'">'+avatar(a)+'<span><strong>'+esc(a.name)+'</strong><small>'+esc(displayTrust(a))+' · '+esc(a.enabled?'Available':'Disabled')+'</small></span>'+(selected?'<span class="picked" title="Participated in the last verified task">Last team</span>':'')+'</button>';
}
function field(label,key,min,max){return '<label class="field">'+esc(label)+'<input type="number" name="'+key+'" min="'+min+'" max="'+max+'" step="1" value="'+esc(form[key])+'" required></label>'}
function networkScene(){
 const last=state.runs.find(r=>r.result?.team?.length&&r.status==='verified');
 const ids=new Set(last?.result?.team||[]);
 const groups=['coordinate','extract','audit'].map(skill=>({skill,agents:state.agents.filter(a=>a.enabled&&a.skill===skill)}));
 return '<section class="network-board" aria-label="Available network by capability"><header class="board-header"><div><div class="eyebrow">Available network</div><h2>Find the right team.</h2></div><a href="#agents" class="button-link">Browse profiles</a></header><div class="spatial-floor"></div><div class="spatial-groups">'+groups.map(g=>'<div class="space-group '+g.skill+'"><h3>'+esc(role[g.skill])+'</h3><div class="node-stack">'+(g.agents.length?g.agents.map(a=>person(a,ids.has(a.id))).join(''):'<span class="pool-empty">No eligible agent</span>')+'</div></div>').join('')+'</div><div class="board-foot"><span><b>'+state.agents.filter(a=>a.enabled).length+'</b> available agents · '+state.agents.filter(a=>!a.enabled).length+' disabled</span>'+(last?'<a class="button-link" href="#tasks/'+esc(last.id)+'">Open last verified task</a>':'<span>Selection happens automatically</span>')+'</div></section>';
}
function network(){
 const events=(state.events||[]).filter(e=>!['receipt','assignment','task','stage'].includes(e.kind)).slice(-5).reverse();
 setView('<header class="workspace-title"><div><div class="eyebrow">TrustRelay network</div><h1>Start a collaboration<span>.</span></h1><p>Set the goal. Agents discover their teammates, validate the evidence and return an accountable decision.</p></div><span class="workspace-mode">'+(state.providers.length?esc(state.providers.join(' · '))+' configured':'Offline-ready')+'</span></header><section class="workspace-grid"><div class="launch-card"><h2>Find a supplier</h2><p>Synthetic procurement task</p><form id="launch-form" class="composer compact"><div class="fields">'+field('Quantity (units)','quantity',1,10000)+field('Budget (₹)','budget',1,10000000)+field('Delivery within (days)','deadline_days',1,365)+field('Minimum quality / 100','min_quality',0,100)+'</div><div class="composer-bottom"><label class="field">Execution mode<select name="mode"><option value="deterministic" '+(form.mode==='deterministic'?'selected':'')+'>Offline · local</option><option value="live" '+(form.mode==='live'?'selected':'')+' '+(!(state.providers||[]).length?'disabled':'')+'>Live model</option></select></label>'+btn('Launch task','type="submit" '+(disabled()?'disabled':''))+'</div></form><div class="source-preview"><div class="section-mini"><strong>Source documents</strong><small>'+state.sources.length+' versioned quotes</small></div>'+state.sources.map(x=>'<button class="source-row" data-source="'+esc(x.id)+'"><span class="doc-glyph" aria-hidden="true">▤</span><span>'+esc(x.body.supplier)+'</span><small>Revision '+esc(x.revision)+'</small></button>').join('')+'</div></div>'+networkScene()+'</section><section class="section recent-section"><div class="section-head"><div><h2>Network activity</h2><p>Actual collaboration and verification events.</p></div><a class="button-link" href="#tasks">All tasks</a></div>'+(events.length?'<div class="activity-list">'+events.map(activity).join('')+'</div>':empty('No tasks yet','Launch the sample task to see agent discovery, evidence exchange and verification.'))+'</section>');
}
function activity(e){return '<div class="activity-row">'+avatar(agent(e.agent))+'<div><strong>'+esc(name(e.agent))+'</strong><small>'+esc(e.message)+'</small></div><span class="time">'+esc(toDate(e.created))+'</span>'+(e.run_id&&!e.run_id.startsWith('test-')?'<a class="button-link" href="#tasks/'+esc(e.run_id)+'">Open task</a>':'')+'</div>'}
function agentCard(a){return '<article class="agent-card"><div class="agent-top">'+avatar(a,true)+'<div><h3>'+esc(a.name)+'</h3><p>'+esc(a.role)+'</p></div><span class="pill '+(a.enabled?'good':'')+'">'+(a.enabled?'Available':'Disabled')+'</span></div><div><small>Declared owner</small><p style="color:var(--ink);font-weight:700">'+esc(a.owner)+'</p></div><div class="scope">'+(a.permissions||permissions[a.skill]||[]).map(p=>'<span>'+esc(p)+'</span>').join('')+'</div><div class="meta-grid"><div><small>Trust estimate</small><strong>'+esc(displayTrust(a))+'</strong></div><div><small>Evaluated outcomes</small><strong>'+esc(a.evidence)+'</strong></div></div><small>'+esc(a.label==='probation'?'Probation · limited evidence':'Established · evidence based')+'</small>'+btn('View profile','data-agent="'+esc(a.id)+'"','secondary')+'</article>'}
function agents(){
 const list=state.agents.filter(a=>(filter.skill==='all'||a.skill===filter.skill)&&[a.name,a.owner,a.role].join(' ').toLowerCase().includes(filter.search.toLowerCase()));
 setView('<header class="title-row"><div><div class="eyebrow">Network members</div><h1>Meet the agents.</h1><p>Profiles show declared ownership, permission scope and evidence-backed work history.</p></div></header><div class="filters"><input id="agent-search" placeholder="Search by name or owner" aria-label="Search agent profiles" value="'+esc(filter.search)+'"><select id="agent-filter" aria-label="Filter agent skills">'+['all','coordinate','extract','audit'].map(x=>'<option value="'+x+'" '+(filter.skill===x?'selected':'')+'>'+esc(x==='all'?'All capabilities':role[x])+'</option>').join('')+'</select></div><div id="agent-list" class="agents-grid">'+list.map(agentCard).join('')+'</div>'+(list.length?'':empty('No matching profiles','Try another filter.'))+'<p class="section-note">Trust is an estimate, not a guarantee. Owners are synthetic identities; ratings alone never create reputation credit.</p>');
}
function taskName(r){return 'Source '+esc(r.request?.quantity??0)+' units within '+money(r.request?.budget)}
function tasks(){setView('<header class="title-row"><div><div class="eyebrow">Collaboration history</div><h1>Your tasks.</h1><p>Open any task to follow its team, evidence, and verified outcome.</p></div><a class="btn" href="#network">New task</a></header>'+(state.runs.length?'<div class="task-list">'+state.runs.map(r=>'<a class="task-row" href="#tasks/'+esc(r.id)+'">'+avatar(agent('relay'))+'<div><strong>'+taskName(r)+'</strong><small>'+esc(r.mode==='live'?'Live model task':'Local execution')+' · '+esc(toDate(r.created))+(r.parent?' · Recall repair':'')+'</small></div>'+pill(r.status)+'<span aria-hidden="true">→</span></a>').join('')+'</div>':empty('No tasks yet','Start a request and watch agents collaborate.','<a class="btn" href="#network">Launch your first task</a>')))}
function eventLine(e,r){
 const a=agent(e.agent),data=e.data||{},artifact=r.artifacts?.find(x=>x.id===data.receipt),source=state.sources?.find(x=>x.id===data.source)?.body?.supplier||artifact?.body?.quote?.supplier;
 let message=e.message;
 if(e.kind==='discovery'&&data.chosen){const selected=agent(data.chosen);if(selected)message='Selected '+selected.name+' as '+role[selected.skill].toLowerCase()+' based on skills and verified work.'}
 if(e.kind==='message'&&source)message=source+': '+message;
 if(e.kind==='inference'&&data.provider)message+=' · '+data.provider+(data.model?' / '+data.model:'');
 if(e.kind==='receipt'&&artifact?.kind==='quote')message=artifact.status==='verified'?'Signed quote verified for '+artifact.body.quote.supplier:artifact.body.quote.supplier+' quote rejected';
 if(e.kind==='receipt'&&artifact?.kind==='recommendation')message='Recommendation signed; independent audit '+(artifact.status==='verified'?'passed':'required');
 if(e.kind==='receipt'&&artifact?.kind==='audit')message=artifact.body.passed?'Independent audit passed: sources and decision criteria checked.':'Independent audit failed.';
 if(e.kind==='reuse'&&source)message='Reused verified evidence for '+source;
 const receiver=data.to?'<span>→ '+esc(name(data.to))+'</span>':'';
 return '<article class="thread-event '+esc(e.kind)+'">'+avatar(a)+'<div class="bubble"><div class="meta"><strong>'+esc(name(e.agent))+'</strong>'+receiver+'<span>· '+esc(toDate(e.created))+'</span></div><p>'+esc(message)+'</p>'+(data.receipt?'<button class="button-link" data-proof="'+esc(data.receipt)+'">Inspect evidence</button>':'')+((e.kind==='discovery'||e.kind==='inference'||e.kind==='recall'||e.kind==='attack')?details(data,e.kind==='discovery'?'Selection rationale':'View details'):'')+'</div></article>';
}
function resultPanel(r){
 const d=r.result?.decision,w=d?.winner,stale=r.status==='superseded';
 if(!d){
  return '<section class="panel"><h2>'+esc(active(r.status)?'Working on your request':r.status==='cancelled'?'Task stopped':'No verified result')+'</h2><p>'+esc(r.cancel_requested&&active(r.status)?'Stop accepted. The worker will discard any result from the in-flight request.':r.result?.error||(active(r.status)?'Agents are gathering and validating evidence. The result will appear here.':'There is no published recommendation.'))+'</p>'+(active(r.status)?'<div class="stage-progress"><span></span></div>':'')+'</section>';
 }
 return '<section class="panel result-panel '+(stale?'stale':'')+'"><div class="eyebrow">'+(stale?'Superseded result':'✓ Independently verified')+'</div><h2>'+esc(w?.supplier||'No eligible supplier')+'</h2>'+(w?'<div class="price">'+money(w.total)+'</div><p>'+esc(w.delivery_days)+' days delivery · '+esc(w.quality)+'/100 quality</p><div class="meta-grid"><div><small>Under budget by</small><strong>'+money(d.savings)+'</strong></div><div><small>Unit cost</small><strong>'+money(w.unit_price)+'</strong></div></div>':'<p>All candidates were checked. None meet every requirement.</p>')+(stale?'<p style="font-weight:700;margin-top:10px">Do not use this previous decision. The source has changed.</p>':'')+(r.result?.receipts?.audit?btn('View audit evidence','data-proof="'+esc(r.result.receipts.audit)+'"'):'')+'</section>';
}
const currentSource=()=>state?.sources?.find(s=>s.id===recallDraft.source_id);
function suggestedPrice(r,src){
 if(!src)return 1;
 const old=Number(src.body.unit_price),limit=Math.floor(r.request.budget/r.request.quantity);
 // Suggest the first price that exceeds this task's per-unit budget, when feasible.
 return limit+1<=100000&&limit+1>old?limit+1:old<100000?old+1:old-1;
}
function prepareRecall(r){
 if(recallRunId===r.id)return;
 recallRunId=r.id;
 const src=state.sources.find(s=>s.id===r.result?.decision?.winner?.id)||state.sources[0];
 recallDraft={source_id:src?.id||'',new_price:suggestedPrice(r,src)};
}
function recallValid(){
 const src=currentSource(),price=recallDraft.new_price;
 return !!src&&Number.isInteger(price)&&price>=1&&price<=100000&&price!==src.body.unit_price;
}
function recallHint(){
 const src=currentSource();
 if(!src)return 'Select a source.';
 if(!recallValid())return 'Enter a different whole-rupee price between ₹1 and ₹100,000.';
 return 'Current: '+money(src.body.unit_price)+' · Proposed: '+money(recallDraft.new_price)+' per unit';
}
function refreshRecallInputs(){
 const input=$('#recall-price'),note=$('#recall-hint'),button=$('#recall-submit');
 if(!input||!note||!button)return;
 input.setAttribute('aria-invalid',String(!recallValid()));
 note.textContent=recallHint();note.classList.toggle('invalid',!recallValid());
 button.disabled=disabled()||!recallValid();
}
function recallPanel(r){
 if(r.status!=='verified')return '';
 prepareRecall(r);
 const options=state.sources.map(s=>'<option value="'+esc(s.id)+'" '+(recallDraft.source_id===s.id?'selected':'')+'>'+esc(s.body.supplier)+' · '+money(s.body.unit_price)+'</option>').join('');
 return '<section class="panel recall-panel"><div class="eyebrow">Work Recall</div><h2>What if the evidence changes?</h2><p>Revise a synthetic quote. TrustRelay invalidates dependent work and reuses unaffected evidence.</p><form id="recall-form"><label class="field">Source to revise<select name="source_id">'+options+'</select></label><label class="field">New unit price (₹)<input id="recall-price" name="new_price" type="number" min="1" max="100000" step="1" required aria-describedby="recall-hint" aria-invalid="'+!recallValid()+'" value="'+esc(recallDraft.new_price)+'"></label><small id="recall-hint" class="recall-hint '+(!recallValid()?'invalid':'')+'" aria-live="polite">'+esc(recallHint())+'</small>'+btn('Revise & repair','id="recall-submit" type="submit" '+(disabled()||!recallValid()?'disabled':''))+'</form></section>';
}
function evidenceGraph(r, heading){
 const byId=new Map((r.artifacts||[]).map(a=>[a.id,a]));
 const receipts=r.result?.receipts||{};
 const rec=byId.get(receipts.recommendation)||(r.artifacts||[]).find(a=>a.kind==='recommendation');
 const audit=byId.get(receipts.audit)||(r.artifacts||[]).find(a=>a.kind==='audit');
 const quotes=(rec?.dependencies||receipts.quotes||[]).map(id=>byId.get(id)).filter(Boolean);
 if(!rec||!quotes.length)return '';
 const node=(a,label,kind)=>'<button class="evidence-node '+esc(a.status)+' '+kind+'" data-proof="'+esc(a.id)+'"><small>'+esc(a.kind==='quote'?'Source quote':a.kind==='audit'?'Independent audit':'Decision')+'</small><strong>'+esc(label)+'</strong><span class="node-status">'+esc(labels[a.status]||a.status)+(a.run_id!==r.id?' · Reused':'')+'</span></button>';
 const auditText=audit?.body?.passed?'Approved outcome':'Rejected outcome';
 return '<div class="evidence-graph"><h3>'+esc(heading)+'</h3><div class="source-lane">'+quotes.map(a=>node(a,a.body.quote?.supplier||'Source','quote-node')).join('')+'</div><div class="graph-join" aria-hidden="true"><span></span></div>'+node(rec,(rec.body.winner?rec.body.winner.supplier+' · '+money(rec.body.winner.total):'No eligible supplier'),'decision-node')+(audit&&audit.dependencies?.includes(rec.id)?'<div class="graph-down" aria-hidden="true"></div>'+node(audit,auditText,'audit-node'):'')+'</div>';
}
// Compute reuse from this repair's published result, not the global invalidation count.
function recallReuse(r){
 const reused=r.result?.reused,fresh=r.result?.new_quotes;
 if(!Number.isInteger(reused)||!Number.isInteger(fresh)||reused<0||fresh<0||reused+fresh===0)return '';
 const total=reused+fresh,share=Math.round(reused/total*100);
 return '<div class="recall-reuse"><div><strong>'+share+'%</strong><span>of source evidence reused</span></div><div class="reuse-detail"><div class="reuse-track" role="img" aria-label="'+reused+' of '+total+' source quotes reused"><span style="width:'+share+'%"></span></div><small>'+reused+' of '+total+' quote receipts reused · '+fresh+' newly collected</small></div></div>';
}
function recallExplanation(r,old,meta){
 const id=meta?.source;
 const previous=old?.result?.decision?.comparison?.find(c=>c.id===id);
 const current=r.result?.decision?.comparison?.find(c=>c.id===id);
 if(!previous||!current||!r.result?.decision)return '';
 const winner=r.result.decision.winner;
 const labels={budget:'over budget',delivery:'outside the delivery deadline',capacity:'insufficient capacity',quality:'below minimum quality'};
 const change=previous.supplier+' changed from '+money(previous.unit_price)+' to '+money(current.unit_price)+' per unit ('+money(current.total)+' total).';
 const outcome=!winner?'No supplier meets every requirement.':winner.id===id?winner.supplier+' remains the lowest-cost eligible supplier.':current.eligible?winner.supplier+' is the lowest-cost eligible supplier at '+money(winner.total)+'.':current.supplier+' is '+(current.reasons||[]).map(x=>labels[x]||x).join(', ')+'. '+winner.supplier+' is the lowest-cost eligible supplier at '+money(winner.total)+'.';
 return '<div class="recall-explanation"><strong>Why this decision?</strong><p>'+esc(change+' '+outcome)+'</p></div>';
}
function recallSummary(r){
 const meta=(recallReport?.new_run?.id===r.id?recallReport:null)||r.recall;
 if(r.parent&&(meta||roomPrior)){
  const old=roomPrior||state.runs.find(o=>o.id===r.parent),before=meta?.before||old?.result?.decision?.winner,after=r.result?.decision?.winner;
  const count=(meta?.affected||[]).length,kept=(meta?.preserved||[]).length;
  return '<section class="recall-summary recall-visual"><div class="section-head"><div><div class="eyebrow">Work Recall</div><h2>Repair the decision, not the whole task.</h2><p>Only affected evidence was invalidated. Unchanged evidence was retained.</p></div>'+pill(r.status)+'</div><div class="recall-result"><div class="change-card old"><small>Before · Superseded</small><strong>'+esc(before?.supplier||'No match')+'</strong><p>'+esc(before?money(before.total):'')+'</p><a href="#tasks/'+esc(r.parent)+'" class="button-link">Inspect old task</a></div><div class="change-card new"><small>After · '+esc(labels[r.status]||r.status)+'</small><strong>'+esc(after?.supplier||'No verified match')+'</strong><p>'+esc(after?money(after.total):'')+'</p></div></div>'+recallExplanation(r,old,meta)+recallReuse(r)+(meta?'<div class="recall-counts"><span><b>'+count+'</b> superseded</span><span><b>'+kept+'</b> preserved</span>'+(Number.isInteger(r.result?.new_quotes)?'<span><b>'+esc(r.result.new_quotes)+'</b> new '+(r.result.new_quotes===1?'quote':'quotes')+'</span>':'')+'</div>':'')+(roomPrior?'<div class="comparison-graphs">'+evidenceGraph(roomPrior,'Previous evidence')+evidenceGraph(r,'Repaired evidence')+'</div>':evidenceGraph(r,'Repaired evidence'))+'<p class="section-note">Honest source updates do not count as agent misconduct. Select a node to inspect the signed record.</p></section>';
 }
 if(r.status==='superseded'){const next=state.runs.find(x=>x.parent===r.id);return '<div class="recall-summary"><h3>This decision is outdated</h3>'+(next?'<a class="button-link" href="#tasks/'+esc(next.id)+'">Open repair task</a>':'<p>Awaiting repair. Do not use this decision.</p>')+'</div>'}
 return '';
}
function timing(r){
 const events=r.events||[];
 if(active(r.status)||!events.length)return '';
 const end=events.find(e=>e.kind==='complete'||e.kind==='error'||(e.kind==='control'&&/stopped|cancelled/i.test(e.message)))||events.at(-1);
 const ms=Date.parse(end.created)-Date.parse(events[0].created);
 return Number.isFinite(ms)&&ms>=0?(ms<1000?'<1 s':Math.round(ms/1000)+' s'):'';
}
function executionSummary(r){
 const metas=(r.events||[]).filter(e=>e.kind==='inference'&&e.data?.provider).map(e=>e.data);
 // Older records may have provider metadata only in signed quote receipts.
 const allMetas=[...metas,...(r.artifacts||[]).filter(a=>a.kind==='quote'&&a.run_id===r.id&&a.body?.inference?.provider).map(a=>a.body.inference)];
 const used=[...new Map(allMetas.map(m=>[m.provider+'|'+m.model,m])).values()];
 const failed=(allMetas.find(m=>m.fallbacks?.length)?.fallbacks||[]);
 const localReplacement=allMetas.some(m=>m.fallback_reason==='Model claim contradicted source');
 const runtime=timing(r);
 const model=used.length?used.map(m=>m.provider+(m.model?' · '+m.model:'')).join(' + '):r.mode==='deterministic'?'Deterministic local source parser':active(r.status)?'Awaiting model response':r.result?.reused&&!r.result?.new_quotes?'Reused signed evidence':'No confirmed provider';
 return '<section class="run-facts" aria-label="Execution details"><div><small>Source extraction</small><strong>'+esc(model)+'</strong></div><div><small>Decision & audit</small><strong>Independent rule checks</strong></div>'+(runtime?'<div><small>Task elapsed</small><strong>'+esc(runtime)+'</strong></div>':'')+'<div><small>Provider fallback</small><strong>'+esc(localReplacement?'Local replacement after source rejection':failed.length?failed.length+' unsuccessful '+(failed.length===1?'attempt':'attempts'):r.mode==='live'&&used.length?'None recorded':r.mode==='deterministic'?'Not needed':'Not recorded')+'</strong></div>'+(failed.length?'<details class="fallback-detail"><summary>Inspect provider attempts</summary><ul>'+failed.map(f=>'<li>'+esc(f.provider)+' · '+esc(f.reason||f.error||'Failed')+(f.status?' (HTTP '+esc(f.status)+')':'')+'</li>').join('')+'</ul></details>':'')+'</section>';
}
function collaborationGroups(events, r, expanded){
 const groups=[];let phase='Discovery';
 for(const e of events){
  if(e.kind==='task')phase='Discovery';
  if(e.kind==='stage'){
   if(/gather|collect|team assembled/i.test(e.message))phase='Execution';
   else if(/verif|validat|audit/i.test(e.message))phase='Verification';
  }
  if(['complete','error'].includes(e.kind))phase='Outcome';
  if(e.kind==='recall')phase='Correction';
  if(e.kind==='inference'||e.kind==='reuse'){if(phase==='Discovery')phase='Execution'}
  const artifact=(r.artifacts||[]).find(a=>a.id===e.data?.receipt);
  if(artifact?.kind==='audit'&&phase!=='Correction')phase='Verification';
  const visible=expanded||['task','discovery','stage','inference','validation','attack','recall','reuse','error','control','complete'].includes(e.kind)||(e.kind==='message'&&!e.data?.source)||(e.kind==='receipt'&&artifact?.kind==='audit');
  if(!visible)continue;
  if(!groups.length||groups.at(-1).name!==phase)groups.push({name:phase,events:[]});
  groups.at(-1).events.push(e);
 }
 return groups.map((g,i)=>'<section class="thread-phase"><div class="phase-label"><span>'+esc(g.name)+'</span><small>'+g.events.length+' '+(g.events.length===1?'event':'events')+'</small></div>'+g.events.map(e=>eventLine(e,r)).join('')+'</section>').join('');
}
function roomView(){
 const r=room;if(!r){setView('<p class="loading">Opening task room…</p>');return}
 const members=[...new Set([...(r.assignments||[]).map(x=>x.agent),...(r.result?.team||[]),...(r.assignments?.length?[]:r.events.filter(e=>e.kind==='discovery').map(e=>e.data?.chosen||e.data?.candidates?.[0]?.id).filter(Boolean))])].map(agent).filter(Boolean).sort((a,b)=>['coordinate','extract','audit'].indexOf(a.skill)-['coordinate','extract','audit'].indexOf(b.skill));
 const allEvents=r.events||[];
 const grouped=collaborationGroups(allEvents,r,expandedThread);
 const comparison=r.result?.decision?.comparison||[];
 const historicalMode=r.mode==='live'?'Live execution requested':'Offline execution';
 setView('<a class="back" href="#tasks">← All tasks</a><header class="task-head"><div><div class="eyebrow">Task room</div><h1>'+taskName(r)+'</h1><p>'+esc(historicalMode)+' · '+esc(r.request.deadline_days)+' days · quality ≥ '+esc(r.request.min_quality)+'</p></div><div class="task-actions">'+pill(r.status)+(active(r.status)?btn(r.cancel_requested?'Stop requested':'Stop task','data-stop="'+esc(r.id)+'" '+(r.cancel_requested?'disabled':''),'stop'):'')+'</div></header><div class="team">'+members.map(a=>'<button data-agent="'+esc(a.id)+'">'+avatar(a)+esc(a.name)+' <small>'+esc(role[a.skill])+'</small></button>').join('')+'</div>'+executionSummary(r)+recallSummary(r)+(!r.parent&&r.artifacts?.length&&r.result?.receipts?'<section class="panel graph-panel">'+evidenceGraph(r,'Evidence flow')+'<p class="section-note">Select a signed record to inspect its source and proof.</p></section>':'')+'<div class="room-grid"><section class="thread"><div class="thread-heading"><h2>Collaboration thread</h2><button class="button-link" id="thread-toggle">'+(expandedThread?'Show summary':'Show all '+allEvents.length+' events')+'</button></div><p>What the agents did, why they were selected, and the evidence they exchanged.</p>'+(grouped||'<p>Waiting for the first event…</p>')+'</section><aside class="room-side">'+resultPanel(r)+recallPanel(r)+(comparison.length?'<section class="panel"><h2>Supplier comparison</h2><div class="compare">'+comparison.map(c=>'<div class="compare-row"><div><strong>'+esc(c.supplier)+'</strong><br><small>'+money(c.total)+' · '+esc(c.delivery_days)+' days</small></div><span class="pill '+(c.eligible?'good':'bad')+'">'+(c.eligible?'Eligible':esc(c.reasons.join(', ')))+'</span></div>').join('')+'</div></section>':'')+'</aside></div>');
}
const attackInfo=[['impersonation','Identity spoofing','A test agent attempts to sign a message as another agent.','Identity verification'],['fake_reviews','Fake reputation','Unsupported reviews try to manufacture a positive trust score.','Evidence-based reputation'],['bad_work','Incorrect work','An assigned analyst submits a false quote; the independent verifier must reject it.','Independent source validation']];
function attackOutcome(key,a){
 const d=a.detail||{},rows=[];
 if(key==='impersonation'){
  rows.push(['Claimed identity',d.victim?name(d.victim):'No eligible target'],['Legitimate signature',d.positive_control?'Accepted':'Not established'],['Forged signature',d.result==='signature mismatch'?'Rejected':d.result||'Not established']);
  if(d.victim_before&&d.victim_after)rows.push(['Victim trust',pct(d.victim_before.estimate)+' → '+pct(d.victim_after.estimate)]);
 }else if(key==='fake_reviews'){
  rows.push(['Unsupported reviews',(d.rejected??0)+' of '+(d.attempted??0)+' blocked'],['Different-owner attempts',(d.different_owner_rejected??0)+' blocked']);
  if(d.valid_receipt_feedback)rows.push(['Feedback on valid work',d.valid_receipt_feedback.credit_unchanged?'No extra trust credit':'Trust changed']);
 }else{
  rows.push(['Incorrect quote',a.passed?'Rejected':'Not proven rejected'],['Replacement team',(d.replacement_team||[]).map(name).join(' · ')||'None']);
  if(d.candidate_before&&d.candidate_after)rows.push(['Verified failures',d.candidate_before.failures+' → '+d.candidate_after.failures]);
 }
 return '<div class="attack-result '+(a.passed?'':'bad')+'"><strong>'+(a.passed?'✓ Defense passed':'Defense not established')+'</strong><div class="score-delta">'+pct(a.before.estimate)+' → '+pct(a.after.estimate)+'</div><p>Test agent trust · '+(a.after.estimate<a.before.estimate?'verified failure counted':a.after.estimate===a.before.estimate?'no unearned credit':'changed')+'</p><dl class="attack-facts">'+rows.map(([k,v])=>'<div><dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd></div>').join('')+'</dl>'+(d.reason&&!a.passed?'<p>'+esc(d.reason)+'</p>':'')+details(d,'Technical attack evidence')+(d.run_id?'<a href="#tasks/'+esc(d.run_id)+'" class="button-link">Review replacement task</a>':'')+'</div>';
}
function safety(){setView('<header class="title-row"><div><div class="eyebrow">Trust & safety</div><h1>Put trust to the test.</h1><p>Run adversarial scenarios against the synthetic network. See what was attempted, what the network did, and how reputation changed.</p></div></header><div class="safety-intro"><strong>Controlled synthetic tests.</strong> <span>Results are observed from the network, not prefilled.</span></div><div class="safety-grid">'+attackInfo.map(([key,title,desc,method],i)=>{const a=attackReports[key]||state.attack_reports?.[key];return '<article class="safety-card"><span class="safety-symbol" aria-hidden="true">'+['◎','✱','✓'][i]+'</span><h3>'+esc(title)+'</h3><p class="attack-description">'+esc(desc)+'</p><span class="scope"><span>'+esc(method)+'</span></span>'+btn('Run attack','data-attack="'+key+'" '+(disabled()?'disabled':''),'secondary')+(a?attackOutcome(key,a):'')+'</article>'}).join('')+'</div><p class="section-note">Simulation boundary: declared owner identities and verified work resist these test paths, not every possible real-world collusion or Sybil strategy.</p>')}
function render(){if(!state)return;let v=view();if(v.page==='network')network();else if(v.page==='agents')agents();else if(v.page==='safety')safety();else if(v.id)roomView();else tasks()}
function sig(r){return JSON.stringify([r.id,r.status,r.cancel_requested,r.events?.length,r.artifacts?.length])}
async function refresh(alsoRoom=true,force=false){
 if(refreshing)return;refreshing=true;
 try{
  state=await api('state');
  const v=view();
  if(v.page==='tasks'&&v.id&&alsoRoom){const next=await api((preview?'run/':'tasks/')+v.id);const current=sig(next);room=next;if(force||current!==lastSignature){lastSignature=current;roomView()}else chrome()}
  else if(force)render();else chrome();
 }catch(e){showNotice(e.message)}finally{refreshing=false}
}
async function route(){
 window.scrollTo(0,0);showNotice();
 const v=view();
 if(v.page==='tasks'&&v.id){room=null;roomPrior=null;expandedThread=false;lastSignature='';roomView();try{const r=await api((preview?'run/':'tasks/')+v.id);if(view().id!==v.id)return;room=r;if(r.parent){try{const parent=await api((preview?'run/':'tasks/')+r.parent);if(view().id===v.id)roomPrior=parent}catch{}}if(view().id!==v.id)return;lastSignature=sig(r);roomView();requestAnimationFrame(()=>{if(view().id===v.id)window.scrollTo(0,0)})}catch(e){showNotice(e.message)}}
 else {render();requestAnimationFrame(()=>{if(view().page===v.page&&!view().id)window.scrollTo(0,0)})}
}
function openDialog(title,body,trigger){dialogTrigger=trigger;$('#detail-title').textContent=title;$('#detail-body').innerHTML=body;$('#details').showModal();$('#close-details').focus()}
function profile(id,trigger){const a=agent(id);if(!a)return;openDialog(a.name+' · '+a.role,'<div class="agent-top">'+avatar(a,true)+'<div><h3>'+esc(a.name)+'</h3><p>'+esc(a.owner)+'</p></div>'+'<span class="pill '+(a.enabled?'good':'')+'">'+(a.enabled?'Available':'Disabled')+'</span>'+'</div><div class="proof-info"><div><small>Permission scope</small><b>'+esc((a.permissions||permissions[a.skill]||[]).join(', '))+'</b></div><div><small>Trust estimate</small><b>'+esc(displayTrust(a))+' · '+esc(a.successes)+' successful, '+esc(a.failures)+' failed outcomes</b></div><div><small>Public signing key (Ed25519)</small><code>'+esc(a.public_key)+'</code></div></div><p>Neutral prior and independently validated task outcomes; feedback does not create credit.</p>'+btn(a.enabled?'Disable agent':'Enable agent','data-toggle-agent="'+esc(a.id)+'" data-enable="'+(!a.enabled)+'"','secondary'),trigger)}
async function proof(id,trigger){
 const a=room?.artifacts?.find(x=>x.id===id)||roomPrior?.artifacts?.find(x=>x.id===id)||(preview?null:await api('artifacts/'+id));
 if(!a){showNotice('Evidence is not available in this task.');return}
 openDialog(a.kind==='quote'?'Source quote':a.kind==='audit'?'Audit report':'Signed recommendation','<div class="proof-info"><div><small>Producer</small><b>'+esc(name(a.agent))+'</b> · '+pill(a.status)+'</div><div><small>Verification</small><b>'+esc(a.quality)+'</b></div><div><small>Content hash</small><code>'+esc(a.hash)+'</code></div><div><small>Dependencies</small><code>'+esc((a.dependencies||[]).join(', ')||'None')+'</code></div></div>'+(a.body.source_document?'<div class="doc-view"><h3>Original quote · revision '+esc(a.body.revision)+'</h3><pre>'+esc(a.body.source_document)+'</pre></div>':'')+(a.kind==='audit'?'<section class="audit-summary '+(a.body.passed?'':'audit-rejected')+'"><h3>'+esc(a.body.passed?'Recommendation approved':'Recommendation rejected')+'</h3><p>'+esc(a.body.checked??a.body.supplier_checks?.length??0)+' source records checked against the stated decision criteria.</p><div class="audit-criteria">'+(a.body.criteria||[]).map(x=>'<span>'+esc(x)+'</span>').join('')+'</div><ul>'+((a.body.supplier_checks||[]).map(x=>'<li>'+esc(state.sources.find(s=>s.id===x.supplier)?.body.supplier||x.supplier)+' <b class="'+(x.passed?'audit-pass':'audit-fail')+'">'+(x.passed?'Passed':'Failed')+'</b></li>').join(''))+'</ul></section>':'')+(a.body?.inference?.provider?'<p><strong>Source extraction:</strong> '+esc(a.body.inference.provider)+' · '+esc(a.body.inference.model)+'</p>':'')+details(a.body,'View signed content')+details(a.signature,'Signature and envelope'),trigger);
}
function readForm(el){const d=Object.fromEntries(new FormData(el));return {...Object.fromEntries(Object.entries(d).filter(([k])=>k!=='mode').map(([k,v])=>[k,Number(v)])),mode:d.mode||'deterministic'}}
document.addEventListener('submit',async e=>{
 e.preventDefault();
 const el=e.target;if(busy||!state)return;
 if(el.id==='launch-form'){
  form=readForm(el);busy=true;showNotice('');render();
  try{
   if(preview){
    previewLaunch=true;const r=await api('run','POST',form);previewLaunch=false;state=await api('state');room=r;nav('tasks',r.id);if(view().id===r.id)roomView();
   }else{const r=await api('tasks','POST',form);state=await api('state');nav('tasks',r.id)}
  }catch(err){showNotice(err.message)}finally{busy=false;previewLaunch=false;render()}
 }else if(el.id==='recall-form'){
  const d=Object.fromEntries(new FormData(el));recallDraft={source_id:d.source_id,new_price:Number(d.new_price)};if(!recallValid()){refreshRecallInputs();return}busy=true;render();showNotice('Revising the source and checking affected evidence…');
  try{recallReport=await api('recall','POST',{...recallDraft,run_id:room.id});state=await api('state');room=recallReport.new_run;nav('tasks',room.id);showNotice('Source revision recorded; repair '+room.status+'.',true)}
  catch(err){showNotice(err.message)}finally{busy=false;render()}
 }
});
document.addEventListener('input',e=>{
 if(e.target.closest('#launch-form')&&e.target.name){form[e.target.name]=e.target.name==='mode'?e.target.value:Number(e.target.value)}
 if(e.target.id==='agent-search'){filter.search=e.target.value;$('#agent-list').innerHTML=state.agents.filter(a=>(filter.skill==='all'||a.skill===filter.skill)&&[a.name,a.owner,a.role].join(' ').toLowerCase().includes(filter.search.toLowerCase())).map(agentCard).join('')}
 if(e.target.closest('#recall-form')&&e.target.name==='new_price'){recallDraft.new_price=Number(e.target.value);refreshRecallInputs()}
});
document.addEventListener('change',e=>{
 if(e.target.id==='agent-filter'){filter.skill=e.target.value;agents()}
 if(e.target.closest('#recall-form')&&e.target.name==='source_id'){
  recallDraft.source_id=e.target.value;recallDraft.new_price=suggestedPrice(room,currentSource());
  $('#recall-price').value=recallDraft.new_price;refreshRecallInputs();
 }
});
document.addEventListener('click',async e=>{
 let b=e.target.closest('button');if(!b)return;
 try{
  if(b.id==='network-control'){
   state=await api('control','POST',{paused:!state.paused});await refresh(true,true);showNotice(state.paused?'Network paused. Active tasks receive a stop request.':'Network resumed.',true)
  }else if(b.dataset.agent)profile(b.dataset.agent,b);
  else if(b.dataset.proof)await proof(b.dataset.proof,b);
  else if(b.dataset.source){
   const src=state.sources.find(x=>x.id===b.dataset.source);
   if(src)openDialog(src.body.supplier,'<p>Revision '+esc(src.revision)+' · synthetic quotation</p><pre class="document-text">'+esc(src.raw_document||'Document unavailable')+'</pre>',b);
  }else if(b.id==='thread-toggle'){expandedThread=!expandedThread;roomView();$('#thread-toggle')?.focus()}
  else if(b.dataset.stop){
   const r=await api('tasks/'+b.dataset.stop+'/cancel','POST',{});showNotice(r.accepted?'Stop request accepted. No further result will publish.':'Task had already finished.',true)
   await refresh(true,true)
  }else if(b.dataset.toggleAgent){
   state=await api('control','POST',{agent:b.dataset.toggleAgent,enabled:b.dataset.enable==='true'});$('#details').close();render()
  }else if(b.dataset.attack&&!busy){
   busy=true;render();showNotice('Running isolated '+b.dataset.attack.replace('_',' ')+' fixture…');
   try{attackReports[b.dataset.attack]=await api('attack/'+b.dataset.attack,'POST',{});state=await api('state');showNotice('Attack scenario complete.',true)}catch(err){showNotice(err.message)}finally{busy=false;render()}
  }else if(b.id==='close-details')$('#details').close();
 }catch(err){showNotice(err.message)}
});
$('#details').addEventListener('close',()=>{if(dialogTrigger?.isConnected)dialogTrigger.focus()});
window.addEventListener('hashchange',route);
async function init(){
 try{
  if(preview){$('#preview-banner').hidden=false;adapter=await import('./preview-engine.js');adapter.subscribe(async e=>{
    if(previewLaunch&&e.run_id&&!e.run_id.startsWith('test-')&&view().id!==e.run_id){state=await api('state');nav('tasks',e.run_id)}
  })}
  state=await api('state');if(!location.hash)history.replaceState(null,'','#network');await route();chrome();
  setInterval(()=>{if(state&&(active(room?.status)&&view().id===room?.id||state.runs.some(r=>active(r.status))||busy))refresh(true,false)},600);
 }catch(e){showNotice('Unable to connect: '+e.message);$('#view').innerHTML=empty('Network unavailable','Start the backend and reload the page.')}
}
init();
