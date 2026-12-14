"""Local-only demo server. No customer sends; no production credentials or ERP access."""
import argparse, csv, json, secrets, threading, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from classifier import classify, read_inputs
from erp_sandbox import ERP, Block
BASE=Path(__file__).resolve().parent

def read_jsonl(path): return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
def utc(): return datetime.now(timezone.utc).isoformat()
class Pilot:
    def __init__(self, root, model='qwen2.5:3b', url='http://127.0.0.1:11434', provider=None):
        if urlsplit(url).hostname not in {'127.0.0.1','localhost','::1'} or urlsplit(url).scheme!='http': raise ValueError('Use local Ollama HTTP only')
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=False);self.db=self.root/'erp_sandbox.db';self.model=model;self.url=url;self.provider=provider;self.lock=threading.RLock();self.token=secrets.token_urlsafe(32)
        self.inputs={x['source_id']:x for x in read_inputs(BASE/'sample_inputs')};self.fixtures={x['source_id']:x for x in read_jsonl(BASE/'fixture_classifications.jsonl')};self.runs={}
    def log(self,kind,**data):
        with (self.root/'pilot_events.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(dict(timestamp=utc(),event=kind,**data),ensure_ascii=False)+'\n')
    def process(self,p):
        mode=p.get('mode');sid=p.get('source_id');custom=p.get('custom')
        if mode not in {'fixture','live'}:raise ValueError('Select fixture or live mode')
        if custom is not None:
            if mode!='live':raise ValueError('New emails require live Ollama; fixtures are not generated for custom inputs')
            if not isinstance(custom,dict):raise ValueError('Invalid custom input')
            subject=custom.get('subject','');body=custom.get('body','')
            if not isinstance(subject,str) or not isinstance(body,str) or not subject.strip() or not body.strip() or len(subject)>500 or len(body)>12000:raise ValueError('Enter a subject and body within length limits')
            sid='CUSTOM-'+uuid.uuid4().hex[:12];t=dict(source_id=sid,channel='demo',sender='unverified-demo-sender',timestamp=utc(),subject=subject,body=body,metadata={})
        else:
            if not isinstance(sid,str) or sid not in self.inputs:raise ValueError('Select a known sample')
            t=self.inputs[sid]
        with self.lock:
            start=time.perf_counter();rid=uuid.uuid4().hex
            rec=self.fixtures[sid] if mode=='fixture' else classify(t,self.model,self.url,**({'provider':self.provider} if self.provider else {}))
            erp=ERP(self.db)
            try:
                cursor=erp.one('SELECT COALESCE(MAX(seq),0) AS n FROM sandbox_trace')['n'];out=erp.from_classification(rec)
                run=dict(run_id=rid,mode=mode,input=t,classification=rec,**out,latency_ms=round((time.perf_counter()-start)*1000,2),trace_start=cursor,created=utc());self.runs[rid]=run;self.log('investigation',run=run)
                return self.view(rid,erp)
            finally:erp.close()
    def view(self,rid,erp):
        if rid not in self.runs:raise ValueError('Unknown run')
        run=self.runs[rid];pids={p['preview_id'] for p in run['previews']};previews=[]
        for p in run['previews']:
            row=erp.load_preview(p['preview_id']);previews.append({**p,'status':row['state'],'approvals':erp.all('SELECT staff_id,created FROM sandbox_approvals WHERE preview_id=?',(p['preview_id'],))})
        # Each investigation records its own event boundary; subsequent approval events are correlated by preview ID.
        events=[]
        for e in erp.all('SELECT * FROM sandbox_trace WHERE seq>? ORDER BY seq',(run['trace_start'],)):
            e['details']=json.loads(e['details'])
            if e['seq']<=run.get('trace_end',0) or e['details'].get('preview_id') in pids:events.append(e)
        if 'trace_end' not in run:
            run['trace_end']=erp.one('SELECT COALESCE(MAX(seq),0) AS n FROM sandbox_trace')['n'];return self.view(rid,erp)
        return {**run,'previews':previews,'events':events,'executed_actions':[x for x in erp.all('SELECT * FROM sandbox_actions') if x['preview_id'] in pids]}
    def action(self,p,kind):
        with self.lock:
            rid=p.get('run_id');pid=p.get('preview_id');run=self.runs.get(rid) if isinstance(rid,str) else None
            if not run or pid not in {x['preview_id'] for x in run['previews']}:raise ValueError('Preview not associated with selected run')
            erp=ERP(self.db)
            try:
                if kind=='approve':
                    if p.get('reviewed') is not True:raise ValueError('Explicit review confirmation required')
                    result=erp.confirm_local_operator(pid,p.get('staff_id'),'CONFIRM '+str(p.get('fingerprint','')))
                else:result=erp.execute(pid)
                self.log(kind,run_id=rid,result=result);return self.view(rid,erp)
            except Block as e:
                self.log('blocked',run_id=rid,operation=kind,reason=str(e));return {'error':str(e),'run':self.view(rid,erp)}
            finally:erp.close()
    def state(self):
        with self.lock:
            erp=ERP(self.db)
            try:return dict(actions=erp.all('SELECT * FROM sandbox_actions'),escalations=erp.all('SELECT * FROM sandbox_escalations'),previews=erp.all('SELECT * FROM sandbox_previews'),runs=len(self.runs),session=self.root.name)
            finally:erp.close()
    def benchmark(self,mode):
        if mode not in {'fixture','live'}:raise ValueError('Unknown benchmark mode')
        d=BASE/f'results_{mode}'
        if not (d/'summary.json').exists():return {'available':False,'mode':mode}
        with (d/'benchmark.csv').open() as f:rows=list(csv.DictReader(f))
        return {'available':True,'summary':json.loads((d/'summary.json').read_text()),'rows':rows}

def handler(app):
    class Handler(BaseHTTPRequestHandler):
        def send(self,status,data,ctype='application/json'):
            raw=json.dumps(data,ensure_ascii=False).encode() if ctype=='application/json' else data
            self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'");self.end_headers();self.wfile.write(raw)
        def safe_host(self):return self.headers.get('Host') in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
        def do_GET(self):
            if not self.safe_host():return self.send(403,{'error':'Local host required'})
            u=urlsplit(self.path)
            try:
                if u.path in {'/','/app.js','/style.css'}:
                    name={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}[u.path];typ={'/':'text/html; charset=utf-8','/app.js':'application/javascript; charset=utf-8','/style.css':'text/css; charset=utf-8'}[u.path];return self.send(200,(BASE/'web'/name).read_bytes(),typ)
                if u.path=='/api/init':return self.send(200,dict(token=app.token,model=app.model,inputs=list(app.inputs.values()),snapshot='2026-12-01'))
                if u.path=='/api/state':return self.send(200,app.state())
                if u.path=='/api/benchmark':return self.send(200,app.benchmark(parse_qs(u.query).get('mode',['fixture'])[0]))
                return self.send(404,{'error':'Not found'})
            except (ValueError,KeyError,TypeError) as e:return self.send(400,{'error':str(e)})
        def do_POST(self):
            if not self.safe_host() or not secrets.compare_digest(self.headers.get('X-Pilot-Token',''),app.token):return self.send(403,{'error':'Local session token required'})
            if self.headers.get('Origin') not in {None,'http://'+self.headers.get('Host','')}:return self.send(403,{'error':'Invalid origin'})
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=65536:raise ValueError('Invalid request length')
                p=json.loads(self.rfile.read(n));
                if not isinstance(p,dict):raise ValueError('Expected JSON object')
                if self.path=='/api/process':out=app.process(p)
                elif self.path in {'/api/approve','/api/execute'}:out=app.action(p,self.path.split('/')[-1])
                else:return self.send(404,{'error':'Not found'})
                return self.send(409 if 'error' in out else 200,out)
            except (Block,ValueError,TypeError,KeyError) as e:return self.send(400,{'error':str(e)})
    return Handler

def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);p.add_argument('--model',default='qwen2.5:3b');p.add_argument('--url',default='http://127.0.0.1:11434');args=p.parse_args();root=BASE/'demo_sessions'/('session-'+uuid.uuid4().hex[:12]);app=Pilot(root,args.model,args.url);server=ThreadingHTTPServer(('127.0.0.1',args.port),handler(app));print(f'Northstar pilot: http://127.0.0.1:{server.server_port}\nSession: {root}\nCtrl+C to stop. Restart for a fresh sandbox.',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
