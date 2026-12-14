import hashlib, json, tempfile, threading, unittest, urllib.request, urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
from pilot import Pilot, handler, BASE
class PilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        def unavailable(*args):raise OSError('Simulated unavailable model')
        self.app=Pilot(Path(self.tmp.name)/'session',provider=unavailable)
    def process(self,n):return self.app.process({'mode':'fixture','source_id':'TKT-2026-'+n})
    def test_credit_approval_execution_and_idempotence(self):
        r=self.process('1014');p=r['previews'][0];payload=dict(run_id=r['run_id'],preview_id=p['preview_id']);self.assertIn('error',self.app.action(payload,'execute'));self.assertEqual(len(self.app.state()['actions']),0)
        with self.assertRaises(ValueError):self.app.action({**payload,'staff_id':'STF-102','fingerprint':p['fingerprint']},'approve')
        self.assertIn('error',self.app.action({**payload,'staff_id':'STF-102','fingerprint':'fake','reviewed':True},'approve'))
        r=self.app.action({**payload,'staff_id':'STF-102','fingerprint':p['fingerprint'],'reviewed':True},'approve');self.assertEqual(len(r['previews'][0]['approvals']),1)
        r=self.app.action(payload,'execute');self.assertEqual(r['executed_actions'][0]['amount_cents'],165000);self.app.action(payload,'execute');self.assertEqual(len(self.app.state()['actions']),1)
        repeat=self.process('1014');self.assertFalse(repeat['previews']);self.assertEqual(len(self.app.state()['actions']),1)
    def test_block_cold_chain(self):
        r=self.process('1002');self.assertEqual(r['resolution']['decision'],'BLOCK_AND_ESCALATE');self.assertFalse(r['previews']);self.assertTrue(r['escalations'])
    def test_block_split_credit(self):
        r=self.process('1017');self.assertEqual(r['resolution']['decision'],'BLOCK_AND_ESCALATE');self.assertFalse(r['previews'])
    def test_status(self):
        r=self.process('1021');self.assertEqual(r['resolution']['decision'],'RESPOND');self.assertFalse(r['previews'])
    def test_live_failure_no_fallback(self):
        r=self.app.process({'mode':'live','source_id':'TKT-2026-1014'});self.assertEqual(r['classification']['status'],'NEEDS_REVIEW');self.assertEqual(r['resolution']['decision'],'NEEDS_REVIEW');self.assertFalse(r['previews'])
    def test_custom_requires_live(self):
        custom={'subject':'Credit','body':'Issue credit for SHP-9014'}
        with self.assertRaises(ValueError):self.app.process({'mode':'fixture','custom':custom})
        r=self.app.process({'mode':'live','custom':custom});self.assertTrue(r['input']['source_id'].startswith('CUSTOM-'));self.assertFalse(r['previews'])
    def test_trace_isolation(self):
        a=self.process('1002');b=self.process('1014');p=b['previews'][0];self.assertTrue(all(e['seq']<=a['trace_end'] for e in a['events']));self.assertTrue(all(e['seq']>a['trace_end'] for e in b['events']));self.assertTrue((self.app.root/'pilot_events.jsonl').exists())
        with self.assertRaises(ValueError):self.app.action({'run_id':a['run_id'],'preview_id':p['preview_id']},'execute')
    def test_source_unchanged(self):
        db=BASE/'northstar.db';before=hashlib.sha256(db.read_bytes()).hexdigest();self.process('1002');self.process('1014');self.assertEqual(before,hashlib.sha256(db.read_bytes()).hexdigest())
    def test_http_token_and_benchmark(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),handler(self.app));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();self.addCleanup(server.server_close);self.addCleanup(server.shutdown);url=f'http://127.0.0.1:{server.server_port}'
        def get(path):return json.load(urllib.request.urlopen(url+path))
        self.assertEqual(len(get('/api/init')['inputs']),40);self.assertEqual(get('/api/benchmark?mode=fixture')['summary']['tickets']['inputs'],35)
        data=json.dumps({'mode':'fixture','source_id':'TKT-2026-1002'}).encode()
        with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(urllib.request.Request(url+'/api/process',data=data,headers={'Content-Type':'application/json'}))
        self.assertEqual(e.exception.code,403)
        r=json.load(urllib.request.urlopen(urllib.request.Request(url+'/api/process',data=data,headers={'Content-Type':'application/json','X-Pilot-Token':self.app.token})));self.assertEqual(r['resolution']['decision'],'BLOCK_AND_ESCALATE')
if __name__=='__main__':unittest.main(verbosity=2)
