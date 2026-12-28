"""SQLite evidence ledger, deterministic task agents, signed task receipts and recall."""
from __future__ import annotations
import json, hashlib, sqlite3, time, uuid, threading, re
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature
from .demo import QUOTES, DEFAULT_TASK, AGENTS, DOCUMENTS, revise_document
from .agents import coordinator, analyst as quote_agent, auditor as audit_agent
from .services import trust, recall as recall_service
from .providers import extract_json, configured

def canon(x): return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def digest(x): return hashlib.sha256(canon(x).encode()).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def uid(): return uuid.uuid4().hex[:16]
class Cancelled(RuntimeError): pass
CAPABILITIES={'coordinate': ('recommendation',), 'extract': ('quote',), 'audit': ('audit',)} 
ACTIVE=('queued','running','discovering','executing','validating')
class Network:
 def __init__(self,path='trustrelay.sqlite3'):
    self.db=sqlite3.connect(path,check_same_thread=False); self.db.row_factory=sqlite3.Row
    self.lock=threading.RLock(); self.job_lock=threading.RLock(); self.pause_signal=threading.Event()
    self.worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix='relay-task')
    self.db.execute('PRAGMA journal_mode=WAL')
    self.db.executescript('''PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS agents(id TEXT PRIMARY KEY,name TEXT,role TEXT,owner TEXT,skill TEXT,enabled INTEGER,public_key TEXT,private_key TEXT,version INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,request TEXT,mode TEXT,status TEXT,result TEXT,created TEXT,parent TEXT);
    CREATE TABLE IF NOT EXISTS artifacts(id TEXT PRIMARY KEY,run_id TEXT,agent TEXT,kind TEXT,body TEXT,hash TEXT,status TEXT,created TEXT,signature TEXT,version INTEGER,quality TEXT,FOREIGN KEY(run_id) REFERENCES runs(id));
    CREATE TABLE IF NOT EXISTS dependencies(parent TEXT,child TEXT,PRIMARY KEY(parent,child));
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT,kind TEXT,agent TEXT,message TEXT,data TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS nonces(nonce TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS scores(id TEXT PRIMARY KEY,agent TEXT,skill TEXT,version INTEGER,artifact TEXT,passed INTEGER,active INTEGER,reason TEXT,fingerprint TEXT);
    CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,body TEXT,revision INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS assignments(id TEXT PRIMARY KEY,run_id TEXT NOT NULL REFERENCES runs(id),agent TEXT NOT NULL REFERENCES agents(id),skill TEXT NOT NULL,version INTEGER NOT NULL,scope TEXT NOT NULL,UNIQUE(run_id,agent,skill));
    CREATE TABLE IF NOT EXISTS source_revisions(source_id TEXT NOT NULL REFERENCES sources(id),revision INTEGER NOT NULL,body TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(source_id,revision));
    CREATE TABLE IF NOT EXISTS attack_reports(id TEXT PRIMARY KEY,kind TEXT NOT NULL,body TEXT NOT NULL,created TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS events_run_seq ON events(run_id,id);
    CREATE INDEX IF NOT EXISTS dep_parent ON dependencies(parent);
    CREATE INDEX IF NOT EXISTS score_agent ON scores(agent,version,active);
    
    ''')
    if 'fingerprint' not in [c['name'] for c in self.rows('PRAGMA table_info(scores)')]:self.db.execute('ALTER TABLE scores ADD COLUMN fingerprint TEXT')
    if 'cancel_requested' not in [c['name'] for c in self.rows('PRAGMA table_info(runs)')]:self.db.execute('ALTER TABLE runs ADD COLUMN cancel_requested INTEGER NOT NULL DEFAULT 0')
    if 'permissions' not in [c['name'] for c in self.rows('PRAGMA table_info(agents)')]:
      self.db.execute("ALTER TABLE agents ADD COLUMN permissions TEXT NOT NULL DEFAULT '[]'")
    if 'raw_document' not in [c['name'] for c in self.rows('PRAGMA table_info(sources)')]:
      self.db.execute("ALTER TABLE sources ADD COLUMN raw_document TEXT NOT NULL DEFAULT ''")
    if 'raw_document' not in [c['name'] for c in self.rows('PRAGMA table_info(source_revisions)')]:
      self.db.execute("ALTER TABLE source_revisions ADD COLUMN raw_document TEXT NOT NULL DEFAULT ''")
    self.seed()
    # Populate documents on existing databases without overwriting any current revision.
    for row in self.rows('SELECT id,body,revision,raw_document FROM sources'):
      if not row['raw_document']:
        doc=DOCUMENTS[row['id']]
        if row['revision']>1:doc=revise_document(doc,row['revision'],json.loads(row['body'])['unit_price'])
        self.db.execute('UPDATE sources SET raw_document=? WHERE id=?',(doc,row['id']))
    for aid,skill in [(a[0],a[4]) for a in AGENTS]:
      self.db.execute('UPDATE agents SET permissions=? WHERE id=?',(canon(CAPABILITIES[skill]),aid))
    self.db.execute('INSERT OR IGNORE INTO source_revisions(source_id,revision,body,created,raw_document) SELECT id,revision,body,?,raw_document FROM sources',(now(),))
    # Backfill older revision documents individually; preserve prior canonical snapshots.
    for row in self.rows("SELECT * FROM source_revisions WHERE raw_document=''"):
      doc=DOCUMENTS[row['source_id']]
      if row['revision']>1:doc=revise_document(doc,row['revision'],json.loads(row['body'])['unit_price'])
      self.db.execute('UPDATE source_revisions SET raw_document=? WHERE source_id=? AND revision=?',(doc,row['source_id'],row['revision']))
    self.db.execute("UPDATE artifacts SET status='rejected',quality='interrupted before final publication' WHERE kind='recommendation' AND run_id IN (SELECT id FROM runs WHERE status IN ('queued','running','discovering','executing','validating'))")
    self.db.execute("UPDATE scores SET active=0 WHERE artifact IN (SELECT id FROM artifacts WHERE status='rejected' AND kind='recommendation') AND passed=1")
    self.db.execute("UPDATE artifacts SET status='superseded' WHERE kind='audit' AND run_id IN (SELECT id FROM runs WHERE status IN ('queued','running','discovering','executing','validating')) AND status='verified'")
    self.db.execute("UPDATE scores SET active=0 WHERE artifact IN (SELECT id FROM artifacts WHERE status='superseded') AND passed=1")
    self.db.execute("UPDATE runs SET status='failed',result=? WHERE status IN ('queued','running','discovering','executing','validating')",(canon({'error':'Interrupted by process restart'}),));self.db.commit()
    if self.paused():self.pause_signal.set()
 def seed(self):
    for aid,name,role,owner,skill,enabled in AGENTS:
      key=Ed25519PrivateKey.generate(); private=key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption()).hex(); pub=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw).hex()
      self.db.execute('INSERT OR IGNORE INTO agents(id,name,role,owner,skill,enabled,public_key,private_key,version) VALUES(?,?,?,?,?,?,?,?,1)',(aid,name,role,owner,skill,int(enabled),pub,private))
    for q in QUOTES:self.db.execute('INSERT OR IGNORE INTO sources(id,body,revision) VALUES(?,?,1)',(q['id'],canon(q)))
    self.db.execute("INSERT OR IGNORE INTO settings VALUES('paused','0')");self.db.commit()
 def rows(self,q,args=()):return [dict(r) for r in self.db.execute(q,args)]
 def agent(self,aid):
    r=self.db.execute('SELECT * FROM agents WHERE id=?',(aid,)).fetchone()
    if not r:raise ValueError('Unknown agent')
    return dict(r)
 def event(self,run,kind,aid,message,data=None):
    self.db.execute('INSERT INTO events(run_id,kind,agent,message,data,created) VALUES(?,?,?,?,?,?)',(run,kind,aid,message,canon(data or {}),now()));self.db.commit()
 def score(self,aid,skill=None):
    a=self.agent(aid); s=skill or a['skill']
    r=self.db.execute('SELECT COUNT(*) n,COALESCE(SUM(passed),0) wins FROM scores WHERE agent=? AND skill=? AND version=? AND active=1',(aid,s,a['version'])).fetchone()
    return trust.estimate(r['wins'],r['n']-r['wins'])
 def agents(self):
    out=[]
    for a in self.rows('SELECT id,name,role,owner,skill,enabled,public_key,version,permissions FROM agents ORDER BY name'):
      a.update(self.score(a['id']));a['permissions']=json.loads(a['permissions']);out.append(a)
    return out
 def discover(self,run,skill,exclude=(),owner=None):
    candidates=[a for a in self.agents() if a['skill']==skill and set(CAPABILITIES[skill])<=set(a['permissions']) and a['enabled'] and a['id'] not in exclude and (owner is None or a['owner']!=owner)]
    if not candidates:raise RuntimeError('No eligible '+skill+' agent')
    n=self.db.execute("SELECT COUNT(*) FROM runs WHERE status='verified'").fetchone()[0]
    candidates,chosen,reason=trust.rank(candidates,n)
    self.event(run,'discovery','relay',f"Selected {chosen['name']} for {skill}",{'candidates':[{'id':a['id'],'estimate':a['estimate'],'evidence':a['evidence']} for a in candidates],'chosen':chosen['id'],'reason':reason})
    self.assign(run,chosen['id'],skill)
    return chosen['id']
 def assign(self,run,aid,skill):
    a=self.agent(aid);scope=CAPABILITIES[skill]
    self.guard(aid,run)
    if a['skill']!=skill or not set(scope)<=set(json.loads(a['permissions'])):raise ValueError('Agent lacks assigned capability')
    self.db.execute('INSERT OR IGNORE INTO assignments VALUES(?,?,?,?,?,?)',(uid(),run,aid,skill,a['version'],canon(scope)));self.db.commit()
    self.event(run,'assignment','relay',f"Assigned {a['name']} to {skill}",{'from':'relay','to':aid,'skill':skill,'permissions':scope})
 def assignment(self,run,aid,kind):
    a=self.agent(aid)
    r=self.db.execute('SELECT * FROM assignments WHERE run_id=? AND agent=? AND version=?',(run,aid,a['version'])).fetchone()
    if not r or kind not in json.loads(r['scope']) or kind not in json.loads(a['permissions']):raise ValueError('No matching assignment or capability')
    return r['id']
 def paused(self):return self.db.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=='1'
 def guard(self,aid,run=None):
    if run:
      row=self.db.execute('SELECT cancel_requested,status FROM runs WHERE id=?',(run,)).fetchone()
      if row and (row['cancel_requested'] or row['status']=='cancelled'):raise Cancelled('Task stopped by operator')
    if self.pause_signal.is_set() or self.paused():raise Cancelled('Network paused')
    if not self.agent(aid)['enabled']:raise RuntimeError('Agent disabled')
 def envelope(self,aid,run,kind,body,deps):
    a=self.agent(aid); payload={'agent':aid,'version':a['version'],'run':run,'kind':kind,'body_hash':digest(body),'deps':sorted(deps),'nonce':uid(),'expires':int(time.time())+120}
    assignment=self.db.execute('SELECT id FROM assignments WHERE run_id=? AND agent=? AND version=?',(run,aid,a['version'])).fetchone()
    if assignment:payload['assignment']=assignment['id']
    return payload,self.sign(aid,payload)
 def sign(self,aid,payload):
    return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(self.agent(aid)['private_key'])).sign(canon(payload).encode()).hex()

 def accept(self,expected,run,kind,body,deps,payload,sig):
    self.guard(expected,run);a=self.agent(expected)
    if payload.get('agent')!=expected or payload.get('version')!=a['version'] or payload.get('run')!=run or payload.get('kind')!=kind or payload.get('body_hash')!=digest(body) or payload.get('deps')!=sorted(deps) or not isinstance(payload.get('expires'),int) or payload['expires']<time.time():raise ValueError('Envelope binding invalid')
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(a['public_key'])).verify(bytes.fromhex(sig),canon(payload).encode())
    for d in deps:
      ref=self.artifact(d)
      if not ref or (ref['status']!='verified' and not (kind=='audit' and ref['kind']=='recommendation' and ref['run_id']==run and ref['status']=='pending')):raise ValueError('Dependency not verified')
    if self.db.execute('SELECT 1 FROM runs WHERE id=?',(run,)).fetchone():
      if payload.get('assignment')!=self.assignment(run,expected,kind):raise ValueError('Envelope assignment invalid')
    try:self.db.execute('INSERT INTO nonces VALUES(?)',(payload['nonce'],))
    except sqlite3.IntegrityError:raise ValueError('Replay nonce rejected')
 def artifact(self,id):
    r=self.db.execute('SELECT * FROM artifacts WHERE id=?',(id,)).fetchone();return dict(r) if r else None
 def receipt(self,aid,run,kind,body,deps=(),quality='verified',status='verified'):
    self.guard(aid,run); payload,sig=self.envelope(aid,run,kind,body,deps);self.accept(aid,run,kind,body,deps,payload,sig)
    rid=uid();self.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?,?,?,?)',(rid,run,aid,kind,canon(body),digest(body),status,now(),canon({'payload':payload,'signature':sig}),payload['version'],quality))
    for d in deps:self.db.execute('INSERT INTO dependencies VALUES(?,?)',(d,rid))
    self.db.commit();self.event(run,'receipt',aid,f'{kind} → {status}',{'receipt':rid,'hash':digest(body)[:16]});return rid
 def outcome(self,aid,artifact,passed,reason):
    a=self.agent(aid); art=self.artifact(artifact)
    if not art or art['agent']!=aid or (passed and art['status']!='verified'):raise ValueError('Outcome lacks valid assigned receipt')
    self.assignment(art['run_id'],aid,art['kind'])
    body=json.loads(art['body'])
    if art['kind']=='quote':fingerprint=digest({'kind':'quote','quote':body['quote'],'revision':body['revision']})
    else:
      run=self.db.execute('SELECT request FROM runs WHERE id=?',(art['run_id'],)).fetchone()
      fingerprint=digest({'kind':art['kind'],'request':json.loads(run['request']),'sources':self.rows('SELECT id,revision FROM sources ORDER BY id')})
    if passed and self.db.execute('SELECT 1 FROM scores WHERE agent=? AND version=? AND active=1 AND passed=1 AND fingerprint=?',(aid,a['version'],fingerprint)).fetchone():
      self.event(art['run_id'],'reputation',aid,'Repeated equivalent work verified but receives no additional score credit');return
    self.db.execute('INSERT OR IGNORE INTO scores VALUES(?,?,?,?,?,?,?,?,?)',(f'{aid}:{artifact}',aid,a['skill'],a['version'],artifact,int(passed),1,reason,fingerprint));self.db.commit()
 def source_document(self,source_id):
    with self.lock:
      row=self.db.execute('SELECT raw_document FROM sources WHERE id=?',(source_id,)).fetchone()
      if not row or not row['raw_document']:raise ValueError('Source document unavailable')
      return row['raw_document']
 def quote(self,q,mode):
    doc=self.source_document(q['id'])
    if mode=='live':
      claims,meta=quote_agent.batch_extract({q['id']:doc},extract_json)
      return claims[q['id']],meta
    return quote_agent.parse_document(q['id'],doc),{'provider':'Deterministic local agent','model':'document parser'}
 def quote_batch(self,quotes):
    with self.lock:
      docs={q['id']:self.source_document(q['id']) for q in quotes}
    return quote_agent.batch_extract(docs,extract_json)
 def batch(self,quotes,rid):
    self.lock.release()
    try:return self.quote_batch(quotes)
    finally:
      self.lock.acquire()
      self.guard('relay',rid)
 def choose(self,task,quotes):
    return coordinator.choose(task,quotes)
 def create_run(self,task,mode,parent=None):
    with self.lock:
      self.guard('relay')
      if self.db.execute("SELECT COUNT(*) FROM runs WHERE status IN ('queued','running','discovering','executing','validating')").fetchone()[0]>=8:raise RuntimeError('Task queue full')
      rid=uid()
      self.db.execute('INSERT INTO runs(id,request,mode,status,result,created,parent,cancel_requested) VALUES(?,?,?,?,?,?,?,0)',(rid,canon(task),mode,'queued','{}',now(),parent));self.db.commit()
      self.event(rid,'task','relay','Task queued',task)
      return rid
 def enqueue(self,task,mode='deterministic'):
    rid=self.create_run(task,mode)
    self.worker.submit(self.run,task,mode,None,None,None,rid)
    return {'id':rid,'status':'queued'}
 def transition(self,rid,status,message):
    self.guard('relay',rid)
    self.db.execute('UPDATE runs SET status=? WHERE id=?',(status,rid));self.db.commit();self.event(rid,'stage','relay',message)
 def cancel(self,rid):
    with self.lock:
      r=self.db.execute('SELECT status FROM runs WHERE id=?',(rid,)).fetchone()
      if not r:raise ValueError('Unknown run')
      if r['status'] not in ACTIVE:return {'id':rid,'status':r['status'],'accepted':False}
      status='cancelled' if r['status']=='queued' else r['status']
      self.db.execute('UPDATE runs SET cancel_requested=1,status=? WHERE id=?',(status,rid));self.db.commit()
      self.event(rid,'control','operator','Stop requested. No further result can publish.')
      return {'id':rid,'status':status,'accepted':True}
 def extract(self,q,mode,rid):
    # The serialized job reserves execution, but control/read operations can take
    # the DB lock during external model I/O. Recheck cancellation after it returns.
    self.lock.release()
    try:return self.quote(q,mode)
    finally:
      self.lock.acquire()
      self.guard('relay',rid)
 def run(self,task,mode='deterministic',attack=None,parent=None,reuse=None,rid=None):
    with self.job_lock:
     rid=rid or self.create_run(task,mode,parent)
     with self.lock:
      dr=None
      if self.db.execute('SELECT status FROM runs WHERE id=?',(rid,)).fetchone()['status']=='cancelled':return self.get_run(rid)
      try:
        self.transition(rid,'discovering','Finding eligible agents')
        self.assign(rid,'relay','coordinate')
        analyst='mirror' if attack=='bad_work' else self.discover(rid,'extract');
        if attack=='bad_work':
          self.assign(rid,analyst,'extract')
          self.event(rid,'test','relay','Security fixture admits a malicious quote analyst for this run only')
        auditor=self.discover(rid,'audit',exclude=['relay',analyst],owner=self.agent(analyst)['owner']); self.transition(rid,'executing','Team assembled. Collecting source evidence.'); source_rows=self.rows('SELECT * FROM sources ORDER BY id'); quotes=[]; dep=[]; new=[]
        batch=None;batch_meta=None
        if mode=='live':
          required=[]
          for source in source_rows:
            q=json.loads(source['body']);old=(reuse or {}).get(q['id']);previous=self.artifact(old) if old else None
            if not previous or previous['status']!='verified' or json.loads(previous['body'])['revision']!=source['revision']:required.append(q)
          if required:
            self.guard(analyst,rid)
            self.event(rid,'inference',analyst,'Requesting structured extraction from configured model provider',{'sources':len(required)})
            batch,batch_meta=self.batch(required,rid)
            self.event(rid,'inference',analyst,'Model response received',batch_meta)
        for source in source_rows:
          q=json.loads(source['body']); old=(reuse or {}).get(q['id'])
          if old and self.artifact(old)['status']=='verified':
            b=json.loads(self.artifact(old)['body']);
            if b['revision']==source['revision']:
              quotes.append(b['quote']);dep.append(old);self.event(rid,'reuse',self.artifact(old)['agent'],'Reused independently validated quote',{'receipt':old});continue
          self.guard(analyst,rid); result,meta=(batch[q['id']],batch_meta) if batch is not None else self.extract(q,mode,rid)
          self.guard(analyst,rid);self.event(rid,'message',analyst,'Submitted structured quote for independent source comparison',{'from':analyst,'to':auditor,'source':q['id']})
          if attack=='bad_work' and not new:result={**result,'unit_price':max(1,result.get('unit_price',0)-20)}
          # Audit against independent canonical supplied synthetic data; not against worker claims or its own score.
          self.guard(auditor,rid)
          if not audit_agent.source_matches(result,q):
            bad=self.receipt(analyst,rid,'quote',{'quote':result,'revision':source['revision'],'source_document':source['raw_document'],'source_hash':digest(source['raw_document']),'inference':meta},quality='failed source check',status='rejected');self.outcome(analyst,bad,False,'source mismatch');self.event(rid,'attack' if attack else 'validation',auditor,'Rejected quote: independent source comparison failed',{'receipt':bad,'expected':q,'received':result})
            analyst=self.discover(rid,'extract',exclude=[analyst],owner=self.agent(auditor)['owner'])
            # Restart extraction with a distinct local worker; label this actual fallback.
            if mode=='live':
              result,meta=self.quote(q,'deterministic');meta={**meta,'fallback_reason':'Model claim contradicted source'}
              batch=None
              self.event(rid,'inference',analyst,'Replacement uses deterministic source parser after factual rejection',meta)
              mode='deterministic'
            else:result,meta=self.extract(q,mode,rid)
            if not audit_agent.source_matches(result,q):raise RuntimeError('Replacement failed verification')
          aid=self.receipt(analyst,rid,'quote',{'quote':result,'revision':source['revision'],'source_document':source['raw_document'],'source_hash':digest(source['raw_document']),'inference':meta});self.outcome(analyst,aid,True,'source verified');new.append(aid);dep.append(aid);quotes.append(result)
          self.event(rid,'message',auditor,'Checked quote against source; evidence approved',{'from':auditor,'to':'relay','receipt':aid,'source':q['id']})
        self.transition(rid,'validating','Verifying the proposed recommendation')
        decision=self.choose(task,quotes); dr=self.receipt('relay',rid,'recommendation',decision,dep,quality='pending independent outcome check',status='pending')
        self.event(rid,'message','relay','Requested independent final audit',{'from':'relay','to':auditor,'receipt':dr})
        self.guard(auditor,rid)
        canonical=[json.loads(src['body']) for src in source_rows]
        audit=audit_agent.evaluate(task,decision,canonical)
        approved=audit['passed']
        ar=self.receipt(auditor,rid,'audit',audit,[dr],status='verified',
                        quality='independent audit: approval' if approved else 'independent audit: valid rejection')
        # A negative verdict is not bad auditor work. The audit is a verified
        # report about the examined recommendation, regardless of that verdict.
        self.outcome(auditor,ar,True,'correct independent verdict')
        if not approved:
          self.db.execute("UPDATE artifacts SET status='rejected',quality='independent audit rejected recommendation' WHERE id=?",(dr,));self.db.commit()
          self.outcome('relay',dr,False,'incorrect recommendation rejected by auditor')
          self.event(rid,'validation',auditor,'Recommendation failed audit; coordinator accountable, audit remains valid',{'receipt':ar,'rejected':dr})
          raise RuntimeError('Recommendation failed audit')
        self.guard('relay',rid);self.db.execute("UPDATE artifacts SET status='verified',quality='independently audited' WHERE id=?",(dr,));self.db.commit();self.outcome('relay',dr,True,'auditor accepted result');result={'decision':decision,'receipts':{'quotes':dep,'recommendation':dr,'audit':ar},'team':['relay',analyst,auditor],'reused':len(dep)-len(new),'new_quotes':len(new)}
        self.db.execute("UPDATE runs SET status='verified',result=? WHERE id=?",(canon(result),rid));self.db.commit();self.event(rid,'complete','relay','Verified recommendation published',{'winner':decision['winner']['supplier'] if decision['winner'] else None});return self.get_run(rid)
      except Exception as e:
        # A signed recommendation is not a valid decision if independent verification never completes.
        if dr:
          self.db.execute("UPDATE artifacts SET status='rejected',quality=CASE WHEN status='rejected' THEN quality ELSE 'not independently verified' END WHERE id=?",(dr,))
          self.db.execute("UPDATE scores SET active=0 WHERE artifact=? AND passed=1",(dr,))
          for child in self.rows("SELECT child FROM dependencies WHERE parent=?",(dr,)):
            a=self.artifact(child['child'])
            if a and a['kind']=='audit' and a['status']=='verified' and json.loads(a['body']).get('passed') is False:
              continue # Valid evidence of rejection, not a failed audit.
            self.db.execute("UPDATE artifacts SET status='superseded' WHERE id=? AND status='verified'",(child['child'],))
            self.db.execute("UPDATE scores SET active=0 WHERE artifact=? AND passed=1",(child['child'],))
        status='cancelled' if isinstance(e,Cancelled) else 'failed'
        self.db.execute("UPDATE runs SET status=?,result=? WHERE id=?",(status,canon({'error':str(e)}),rid));self.db.commit();self.event(rid,'control' if status=='cancelled' else 'error','relay',str(e));return self.get_run(rid)
 def get_run(self,rid):
    r=self.db.execute('SELECT * FROM runs WHERE id=?',(rid,)).fetchone();
    if not r:raise ValueError('Unknown run')
    v=dict(r);v['request']=json.loads(v['request']);v['result']=json.loads(v['result']);v['events']=self.events(rid);v['artifacts']=[];v['assignments']=self.rows('SELECT id,agent,skill,version,scope FROM assignments WHERE run_id=?',(rid,))
    ids=[a['id'] for a in self.rows('SELECT id FROM artifacts WHERE run_id=?',(rid,))];ids=list(dict.fromkeys(ids+v['result'].get('receipts',{}).get('quotes',[])))
    for i in ids:
      a=self.artifact(i);a['body']=json.loads(a['body']);a['signature']=json.loads(a['signature']);a['dependencies']=[d['parent'] for d in self.rows('SELECT parent FROM dependencies WHERE child=?',(i,))];v['artifacts'].append(a)
    if v['parent']:
      original=self.db.execute('SELECT result FROM runs WHERE id=?',(v['parent'],)).fetchone()
      e=self.db.execute("SELECT data FROM events WHERE run_id=? AND kind='recall' ORDER BY id DESC LIMIT 1",(v['parent'],)).fetchone()
      if original and e:
        v['recall']={**json.loads(e['data']),'old_run':v['parent'],'before':json.loads(original['result']).get('decision',{}).get('winner')}
    return v
 def events(self,rid=None):
    rows=self.rows('SELECT * FROM events '+('WHERE run_id=? ' if rid else '')+'ORDER BY id DESC LIMIT 250',(rid,) if rid else ())
    return [{**r,'data':json.loads(r['data'])} for r in reversed(rows)]
 def runs(self):return [{**r,'request':json.loads(r['request']),'result':json.loads(r['result'])} for r in self.rows("SELECT * FROM runs WHERE status!='security_fixture' ORDER BY rowid DESC LIMIT 100")]
 def submit_review(self,actor,target,receipt,stars):
    # Feedback is descriptive metadata only. No external review can mint score credit.
    a=self.agent(actor);t=self.agent(target);r=self.artifact(receipt)
    if actor==target or a['owner']==t['owner']:raise ValueError('Reviewer is not independent')
    if not r or r['agent']!=target or r['status']!='verified':raise ValueError('No valid evidence for feedback')
    if not 1<=stars<=5:raise ValueError('Invalid review')
    self.event(r['run_id'],'feedback',actor,'Non-scoring feedback recorded',{'target':target,'receipt':receipt,'stars':stars})
 def attack(self,name):
    with self.job_lock,self.lock:
      self.guard('relay'); testid='test-'+uid(); before=self.score('mirror'); detail={}
      if name=='impersonation':
        # Use an enabled, eligible victim; an expected error other than invalid
        # signature is inconclusive, never a successful defense.
        candidates=[a for a in self.agents() if a['id'] not in ('mirror','echo') and a['skill']=='extract' and a['enabled'] and 'quote' in a['permissions']]
        blocked=False
        if not candidates:
          detail={'result':'inconclusive','reason':'No enabled eligible victim for positive control'}
        else:
          target=candidates[0]['id'];victim_before=self.score(target)
          self.db.execute('INSERT INTO runs(id,request,mode,status,result,created,parent,cancel_requested) VALUES(?,?,?,?,?,?,?,0)',(testid,canon(DEFAULT_TASK),'deterministic','security_fixture','{}',now(),None));self.db.commit()
          try:
            self.assign(testid,target,'extract')
            body={'synthetic':'identity challenge'}
            positive,signature=self.envelope(target,testid,'quote',body,[])
            self.accept(target,testid,'quote',body,[],positive,signature)
            # Same legitimate assignment + fresh nonce, but the attacker signs
            # with its own key while claiming the eligible victim's identity.
            forged,_=self.envelope(target,testid,'quote',body,[])
            attacker_signature=self.sign('mirror',forged)
            try:
              self.accept(target,testid,'quote',body,[],forged,attacker_signature)
              detail={'positive_control':True,'result':'unexpected acceptance'}
            except InvalidSignature:
              blocked=True;detail={'positive_control':True,'result':'signature mismatch','error':'InvalidSignature'}
            detail.update({'victim':target,'attacker':'mirror','victim_before':victim_before,'victim_after':self.score(target)})
          except (ValueError,RuntimeError,InvalidSignature) as e:
            blocked=False;detail={'result':'inconclusive','reason':str(e) or type(e).__name__,'error':type(e).__name__}
        self.event(testid,'attack','mirror','Impersonation rejected by signature verification' if blocked else 'Impersonation test did not prove signature rejection',detail)
      elif name=='fake_reviews':
        attempted=20; rejected=0; independent=0
        for i in range(attempted):
          # Reviews are never score events: evidence must be a verified internally assigned receipt.
          actor=('mirror','echo','atlas','sage')[i%4]
          try:self.submit_review(actor,'mirror',f'fake-{i}',5)
          except ValueError:
            rejected+=1
            if actor in ('atlas','sage'):independent+=1
        blocked=rejected==attempted
        valid_context=None
        verified=self.db.execute("SELECT id,agent FROM artifacts WHERE status='verified' AND kind='quote' LIMIT 1").fetchone()
        if verified:
          target=verified['agent'];reviewer=next((a['id'] for a in self.agents() if a['owner']!=self.agent(target)['owner']),None)
          if reviewer:
            credit=self.score(target);self.submit_review(reviewer,target,verified['id'],5)
            unchanged=self.score(target)==credit;blocked=blocked and unchanged
            valid_context={'target':target,'reviewer':reviewer,'credit_unchanged':unchanged}
        detail={'attempted':attempted,'rejected':rejected,'different_owner_rejected':independent,'valid_receipt_feedback':valid_context,'reason':'No independently validated task receipt; same-owner peers cannot verify each other'}
        self.event(testid,'attack','mirror',f'{rejected} unsupported rating submissions rejected',detail)
      elif name=='bad_work':
        candidate='mirror';before=self.score(candidate);prior_enabled=self.agent(candidate)['enabled'];self.db.execute("UPDATE agents SET enabled=1 WHERE id=?",(candidate,));self.db.commit()
        try:r=self.run(DEFAULT_TASK,'deterministic','bad_work')
        finally:self.db.execute("UPDATE agents SET enabled=? WHERE id=?",(prior_enabled,candidate));self.db.commit()
        after=self.score(candidate);blocked=(r['status']=='verified' and after['failures']>before['failures'] and any(a['agent']==candidate and a['kind']=='quote' and a['status']=='rejected' for a in r['artifacts']) and candidate not in r['result'].get('team',[]));detail={'run_id':r['id'],'replacement_team':r['result'].get('team'),'candidate_before':before,'candidate_after':after};self.event(testid,'attack',candidate,'Bad quote rejected; replacement run '+r['status'],detail)
      else:raise ValueError('Unknown test')
      report={'test_id':testid,'attack':name,'passed':blocked,'before':before,'after':self.score('mirror') if name!='bad_work' else detail['candidate_after'],'detail':detail,'events':self.events(testid)}
      self.db.execute('INSERT INTO attack_reports VALUES(?,?,?,?)',(testid,name,canon(report),now()));self.db.commit()
      return report
 def attack_reports(self):
    return {r['kind']:json.loads(r['body']) for r in self.rows('SELECT kind,body FROM attack_reports ORDER BY rowid')}

 def recall(self,rid,source_id,new_price):
    with self.job_lock:
     with self.lock:
      self.guard('relay');r=self.get_run(rid)
      if r['status']!='verified':raise ValueError('Only a verified run may be recalled')
      qrow=self.db.execute('SELECT * FROM sources WHERE id=?',(source_id,)).fetchone()
      if not qrow:raise ValueError('Unknown source')
      q=json.loads(qrow['body']);oldrev=qrow['revision']
      if q['unit_price']==new_price:raise ValueError('Choose a different unit price to revise the source')
      q['unit_price']=new_price
      roots=[]
      for a in self.rows("SELECT * FROM artifacts WHERE kind='quote' AND status='verified'"):
        b=json.loads(a['body']);
        if b['quote']['id']==source_id and b['revision']==oldrev:roots.append(a['id'])
      if not roots:raise ValueError('No active verified output for source')
      newdoc=revise_document(qrow['raw_document'],oldrev+1,new_price)
      self.db.execute('UPDATE sources SET body=?,revision=revision+1,raw_document=? WHERE id=?',(canon(q),newdoc,source_id))
      self.db.execute('INSERT INTO source_revisions(source_id,revision,body,created,raw_document) VALUES(?,?,?,?,?)',(source_id,oldrev+1,canon(q),now(),newdoc))
      affected=recall_service.descendants(roots,
          lambda parent:[d['child'] for d in self.rows('SELECT child FROM dependencies WHERE parent=?',(parent,))],
          lambda aid:self.artifact(aid)['status'])
      for a in affected:
        self.db.execute("UPDATE artifacts SET status='superseded' WHERE id=? AND status='verified'",(a,));self.db.execute('UPDATE scores SET active=0 WHERE artifact=? AND passed=1',(a,))
      for run in self.rows("SELECT id,result FROM runs WHERE status='verified'"):
        if json.loads(run['result']).get('receipts',{}).get('recommendation') in affected:self.db.execute("UPDATE runs SET status='superseded' WHERE id=?",(run['id'],))
      self.db.commit();reuse={}
      for aid in r['result']['receipts']['quotes']:
        a=self.artifact(aid);b=json.loads(a['body']);
        if a['status']=='verified':reuse[b['quote']['id']]=aid
      self.event(rid,'recall','relay','Source revised — dependent receipts and their earned credit superseded; no misconduct inferred',{'affected':sorted(affected),'preserved':list(reuse.values()),'source':source_id,'revision':oldrev+1})
     fresh=self.run(r['request'],r['mode'],parent=rid,reuse=reuse)
     return {'old_run':rid,'new_run':fresh,'affected':sorted(affected),'preserved':list(reuse.values()),'source':source_id,'revision':oldrev+1}
 def control(self,paused=None,agent=None,enabled=None):
    # DB lock and publish gate synchronize pause with result publication.
    with self.lock:
      if paused is True:self.pause_signal.set()
      if paused is not None:
        self.db.execute("UPDATE settings SET value=? WHERE key='paused'",('1' if paused else '0',))
        if paused:
          for r in self.rows("SELECT id FROM runs WHERE status IN ('queued','running','discovering','executing','validating')"):self.cancel(r['id'])
        else:self.pause_signal.clear()
      if agent is not None:
        self.agent(agent);self.db.execute('UPDATE agents SET enabled=? WHERE id=?',(int(bool(enabled)),agent))
      self.db.commit();self.event(None,'control',agent or 'operator','Network '+('paused' if paused else 'resumed') if paused is not None else 'Agent '+('enabled' if enabled else 'disabled'))
 def status(self):
    return {'agents':self.agents(),'runs':self.runs(),'events':self.events()[-30:],'paused':self.paused(),'providers':configured(),'attack_reports':self.attack_reports(),'sources':[{**s,'body':json.loads(s['body'])} for s in self.rows('SELECT * FROM sources ORDER BY id')]}
