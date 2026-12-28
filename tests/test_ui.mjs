/* Isolated UI rendering and validation checks, no browser or external API. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {test} from 'node:test';
const source=readFileSync(new URL('../trustrelay/static/app.js',import.meta.url),'utf8');
function context(){
 const elements=new Map();
 const el=id=>{if(!elements.has(id))elements.set(id,{innerHTML:'',textContent:'',value:'',disabled:false,addEventListener(){},showModal(){},focus(){},setAttribute(){},classList:{toggle(){}}});return elements.get(id)};
 const ctx=vm.createContext({document:{body:{dataset:{mode:'backend'}},querySelector:el,addEventListener(){},querySelectorAll(){return[]}},sessionStorage:{getItem(){return null}},window:{addEventListener(){}},console});
 vm.runInContext(source.replace(/\ninit\(\);\s*$/,'\n'),ctx);
 vm.runInContext(`
 state={paused:false,agents:[{id:'atlas',name:'Atlas',skill:'extract',enabled:1},{id:'relay',name:'Relay',skill:'coordinate',enabled:1},{id:'iris',name:'Iris',skill:'audit',enabled:1}],sources:[{id:'fern',body:{supplier:'Fern Works',unit_price:74}},{id:'orbit',body:{supplier:'Orbit Print',unit_price:82}}],runs:[]};
 room={id:'demo',request:{quantity:100,budget:9000},mode:'live',status:'verified',result:{decision:{winner:{id:'fern'}}},artifacts:[],events:[]};
 `,ctx);
 return {ctx,el,run:code=>vm.runInContext(code,ctx)};
}
test('Recall chooses a distinct price and invalidates unchanged or invalid input',()=>{
 const {run}=context();
 assert.match(run('recallPanel(room)'),/Current: ₹74 · Proposed: ₹91/);
 assert.equal(run('recallDraft.new_price=74;recallValid()'),false);
 assert.match(run('recallPanel(room)'),/id="recall-submit" type="submit" disabled/);
 assert.equal(run('recallDraft.new_price=91;recallValid()'),true);
 assert.equal(run('recallDraft.new_price=0;recallValid()'),false);
 assert.equal(run('recallDraft.new_price=74.5;recallValid()'),false);
 assert.equal(run('suggestedPrice(room,{body:{unit_price:100000}})'),99999);
});
test('Actual provider, reason for fallback and observed elapsed time are rendered',()=>{
 const {run}=context();
 run(`room.events=[{kind:'task',created:'2026-12-28T07:00:00Z',data:{}},{kind:'inference',created:'2026-12-28T07:00:03Z',data:{provider:'Gemini',model:'gemini-3.1-flash-lite',fallbacks:[{provider:'Groq',status:429,error:'HTTPStatusError'}]}},{kind:'complete',created:'2026-12-28T07:00:04Z',data:{}}]`);
 const html=run('executionSummary(room)');
 assert.match(html,/Gemini · gemini-3.1-flash-lite/);
 assert.match(html,/4 s/);
 assert.match(html,/1 unsuccessful attempt/);
 assert.match(html,/Groq · HTTPStatusError \(HTTP 429\)/);
 assert.match(run('room.events=[];executionSummary(room)'),/No confirmed provider/);
});
test('Collaboration phases follow event chronology',()=>{
 const {run}=context();
 run(`room.events=['Task queued','Team assembled. Collecting source evidence.','Verifying the proposed recommendation','Verified recommendation published'].map((message,i)=>({kind:['task','stage','stage','complete'][i],message,agent:'relay',data:{},created:'2026-12-28T07:00:00Z'}))`);
 const html=run('collaborationGroups(room.events,room,false)');
 for(const phase of ['Discovery','Execution','Verification','Outcome'])assert.match(html,new RegExp('>'+phase+'<'));
 assert.ok(html.indexOf('Discovery')<html.indexOf('Execution')&&html.indexOf('Execution')<html.indexOf('Verification')&&html.indexOf('Verification')<html.indexOf('Outcome'));
});
test('Attack summary renders actual fixture results and preserves technical evidence',()=>{
 const {run}=context();
 const html=run(`attackOutcome('fake_reviews',{passed:true,before:{estimate:.5},after:{estimate:.5},detail:{attempted:20,rejected:20,different_owner_rejected:10,valid_receipt_feedback:{credit_unchanged:true}}})`);
 assert.match(html,/20 of 20 blocked/);
 assert.match(html,/No extra trust credit/);
 assert.match(html,/Technical attack evidence/);
 assert.match(run(`attackOutcome('impersonation',{passed:false,before:{estimate:.5},after:{estimate:.5},detail:{result:'inconclusive',reason:'No target'}})`),/Defense not established/);
});
test('Previously selected team is not presented as already assigned to a new task',()=>{
 const {run}=context();
 assert.match(run("person(state.agents[0],true)"),/Last team/);
});
test('Recall summary displays actual quote reuse and explains changed decision from historical records',()=>{
 const {run}=context();
 run(`
 room.parent='old';room.recall={source:'fern',affected:['a','b','c'],preserved:['d','e','f']};
 room.result={reused:3,new_quotes:1,decision:{winner:{id:'orbit',supplier:'Orbit Print',total:8200},comparison:[{id:'fern',supplier:'Fern Works',unit_price:99,total:9900,eligible:false,reasons:['budget']}]}};
 roomPrior={id:'old',result:{decision:{winner:{id:'fern',supplier:'Fern Works',total:7400},comparison:[{id:'fern',supplier:'Fern Works',unit_price:74,total:7400,eligible:true,reasons:[]}]}}};
 state.sources[0].body.unit_price=120;
 `);
 const html=run('recallSummary(room)');
 assert.match(html,/>75%<\/strong>/);
 assert.match(html,/3 of 4 quote receipts reused/);
 assert.match(html,/1<\/b> new quote<\/span>/);
 assert.match(html,/Fern Works changed from ₹74 to ₹99 per unit/);
 assert.match(html,/Fern Works is over budget. Orbit Print is the lowest-cost eligible supplier at ₹8,200/);
 assert.doesNotMatch(html,/₹120/);
});
test('Recall metrics are omitted when a completed receipt count is absent',()=>{
 const {run}=context();
 assert.equal(run('recallReuse(room)'), '');
 assert.equal(run('room.result={reused:0,new_quotes:0};recallReuse(room)'), '');
 assert.match(run('room.result={reused:2,new_quotes:2};recallReuse(room)'),/>50%<\/strong>/);
});
test('Recall rationale handles unchanged winner and no eligible supplier',()=>{
 const {run}=context();
 run(`roomPrior={result:{decision:{comparison:[{id:'fern',supplier:'Fern Works',unit_price:74}]}}};room.recall={source:'fern'};room.result={decision:{comparison:[{id:'fern',supplier:'Fern Works',unit_price:75,total:7500,eligible:true,reasons:[]}],winner:{id:'fern',supplier:'Fern Works'}}};`);
 assert.match(run('recallExplanation(room,roomPrior,room.recall)'),/remains the lowest-cost eligible supplier/);
 assert.match(run('room.result.decision.winner=null;recallExplanation(room,roomPrior,room.recall)'),/No supplier meets every requirement/);
});
