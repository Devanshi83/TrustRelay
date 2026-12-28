"""Local-first operator web application. Use only synthetic data."""
import os, secrets
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,model_validator
from .core import Network
from .demo import DEFAULT_TASK

app=FastAPI(title="TrustRelay",version="0.4.4")
db=Network(os.getenv('TRUSTRELAY_DB','trustrelay.sqlite3'))
base=Path(__file__).parent/'static'
app.mount('/static',StaticFiles(directory=base),name='static')
@app.middleware('http')
async def auth(req:Request,call_next):
    if req.url.path.startswith('/api/'):
        token=os.getenv('TRUSTRELAY_OPERATOR_TOKEN','')
        if token and not secrets.compare_digest(req.headers.get('Authorization',''), 'Bearer '+token):
            return JSONResponse({'detail':'Operator token required'},status_code=401)
        # Local-only by default, use explicit token and HTTPS to deploy remotely.
        if not token and req.client.host not in ('127.0.0.1','::1','testclient'):
            return JSONResponse({'detail':'Remote access requires operator token'},status_code=403)
        if not token:
            try:
                host=urlsplit('//'+req.headers.get('host','')).hostname
            except ValueError:
                host=None
            if host not in ('127.0.0.1','::1','localhost','testserver','testclient'):
                return JSONResponse({'detail':'Local workspace requires a loopback Host'},status_code=403)
        # Block cross-origin browser requests, including blind form posts.
        origin=req.headers.get('origin')
        if origin and origin not in (str(req.base_url).rstrip('/'), f'{req.url.scheme}://{req.headers.get("host")}'):
            return JSONResponse({'detail':'Cross-origin request refused'},status_code=403)
    response=await call_next(req)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Cache-Control']='no-store'
    return response
class Task(BaseModel):
    quantity:int=Field(default=100,ge=1,le=10000)
    budget:int=Field(default=9000,ge=1,le=10000000)
    deadline_days:int=Field(default=5,ge=1,le=365)
    min_quality:int=Field(default=85,ge=0,le=100)
    mode:Literal['deterministic','live']='deterministic'
class Recall(BaseModel):
    run_id:str
    source_id:str
    new_price:int=Field(ge=1,le=100000)
class Control(BaseModel):
    paused:bool|None=None
    agent:str|None=None
    enabled:bool|None=None
    @model_validator(mode='after')
    def valid(self):
        if self.paused is None and (self.agent is None or self.enabled is None):raise ValueError('Provide pause or agent state')
        if self.agent is not None and self.enabled is None:raise ValueError('Agent enabled state required')
        return self
def safe(fn,*args):
    try:return fn(*args)
    except (ValueError,RuntimeError) as e:raise HTTPException(400,detail=str(e)) from e
@app.get('/')
def index():return FileResponse(base/'index.html')
@app.get('/api/state')
def state():
    with db.lock:return db.status()
@app.get('/api/run/{rid}')
def get_run(rid:str):
    with db.lock:return safe(db.get_run,rid)
@app.post('/api/run')
def run(t:Task):
    values=t.model_dump();mode=values.pop('mode');return safe(db.run,values,mode)
@app.post('/api/attack/{kind}')
def attack(kind:Literal['impersonation','fake_reviews','bad_work']):return safe(db.attack,kind)
@app.post('/api/recall')
def recall(r:Recall):return safe(db.recall,r.run_id,r.source_id,r.new_price)
@app.post('/api/control')
def control(c:Control):
    safe(db.control,c.paused,c.agent,c.enabled)
    with db.lock:return db.status()

@app.post('/api/tasks',status_code=202)
def launch(t:Task):
    values=t.model_dump();mode=values.pop('mode');return safe(db.enqueue,values,mode)
@app.get('/api/tasks/{rid}')
def task_status(rid:str):
    with db.lock:return safe(db.get_run,rid)
@app.get('/api/tasks/{rid}/events')
def task_events(rid:str,after:int=0):
    with db.lock:
        safe(db.get_run,rid)
        return [e for e in db.events(rid) if e['id']>after]
@app.post('/api/tasks/{rid}/cancel')
def stop(rid:str):return safe(db.cancel,rid)
@app.get('/api/agents')
def profiles():
    with db.lock:return db.agents()
@app.get('/api/artifacts/{aid}')
def evidence(aid:str):
    with db.lock:
        art=db.artifact(aid)
        if not art:raise HTTPException(404,'Unknown evidence')
        return next(a for a in db.get_run(art['run_id'])['artifacts'] if a['id']==aid)

@app.get('/api/attack-reports')
def reports():
    with db.lock:return db.attack_reports()

@app.get('/api/sources/{source_id}/revisions')
def source_history(source_id:str):
    import json
    with db.lock:
        rows=db.rows('SELECT source_id,revision,body,created,raw_document FROM source_revisions WHERE source_id=? ORDER BY revision',(source_id,))
        if not rows:raise HTTPException(404,'Unknown source')
        return [{**r,'body':json.loads(r['body'])} for r in rows]
