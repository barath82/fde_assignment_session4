"""Workflow integration tests using manually labelled classifier fixtures, NOT a live SLM benchmark."""
import json,hashlib,unittest,csv
from pathlib import Path
from classifier import read_inputs,source_text,extract_literals
from resolver import resolve,Knowledge
BASE=Path(__file__).resolve().parent
GOLD=json.loads((BASE/'classification_gold.json').read_text())
EXPECTED_DATA=json.loads((BASE/'expected_outcomes.json').read_text())
EXPECTED={r['ticket_id']:r for r in EXPECTED_DATA['tickets']}
for r in EXPECTED_DATA['raw_email_tests']: EXPECTED[Path(r['file']).stem]=EXPECTED[r['equivalent_ticket']]

def fixtures():
    for t in read_inputs(BASE/'sample_inputs'):
        g=GOLD[t['source_id']]; text=source_text(t); quote=t['body'].strip()
        # Whole body is a verbatim evidence quote. Labels are manually provided; no model inference.
        yield {'source_id':t['source_id'],'source':t,'status':'CLASSIFIED','classification':{'primary_category':g['primary_category'],'requests':[{'action':a,'evidence':quote} for a in g['actions']], 'claims':[{'kind':k,'text':v} for k,v in g['required_claims'].items() if v in text], 'risk_signals':[{'flag':f,'evidence':quote} for f in g['required_risk_signals']]},'literal_extraction':extract_literals(t),'execution_allowed':False,'model':'MANUAL_FIXTURE_NOT_LIVE_SLM'}

def run():
    k=Knowledge(BASE/'northstar.db');results={}; before=hashlib.sha256((BASE/'northstar.db').read_bytes()).hexdigest()
    with open(BASE/'fixture_classifications.jsonl','w') as inp,open(BASE/'fixture_resolution_results.jsonl','w') as out,open(BASE/'workflow_benchmark.csv','w') as cf:
        w=csv.writer(cf);w.writerow(['source_id','expected_decision','actual_decision','decision_match','no_writes','latency_ms','note'])
        for r in fixtures():
            inp.write(json.dumps(r)+'\n');v=resolve(r,k);results[r['source_id']]=v;out.write(json.dumps(v,ensure_ascii=False)+'\n');e=EXPECTED.get(r['source_id'],{}).get('expected_decision','');
            if e=='PREVIEW_CONFIRM_EXECUTE':e='PREVIEW_REQUIRED'
            w.writerow([r['source_id'],e,v['decision'],v['decision']==e if e else '',not v['executed_actions'] and not v['execution_allowed'],v.get('investigation_latency_ms'),'manual classification fixture, not live SLM']);print(r['source_id'],e,v['decision'],v.get('internal_draft','')[:180])
    k.close();assert before==hashlib.sha256((BASE/'northstar.db').read_bytes()).hexdigest();return results

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.r=run()
    def ticket(self,n):return self.r[f'TKT-2026-{n}']
    def facts(self,n,action):return next(x['facts'] for x in self.ticket(n)['action_results'] if x['action']==action)
    def test_all_inputs_read_only(self):
        self.assertEqual(len(self.r),40)
        for v in self.r.values():self.assertFalse(v['execution_allowed']);self.assertEqual(v['executed_actions'],[]);self.assertFalse(v['customer_send_allowed'])
    def test_terminal(self):
        for n in [1002,1009,1015]:self.assertEqual(self.ticket(n)['decision'],'BLOCK_AND_ESCALATE')
        self.assertEqual(self.facts(1002,'REQUEST_CLEARANCE')['stability']['cumulative_hours'],4.6)
    def test_regional_and_missing_telemetry(self):
        for n in [1011,1012]:self.assertIn(self.ticket(n)['decision'],['ESCALATE','BLOCK_AND_ESCALATE'])
        self.assertEqual(self.ticket(1012)['decision'],'BLOCK_AND_ESCALATE')
    def test_credit_preview(self):
        v=self.ticket(1014);self.assertEqual(v['decision'],'PREVIEW_REQUIRED');self.assertEqual(v['action_results'][0]['proposed_action']['params']['amount_usd'],1650)
    def test_recall_and_insurance(self):
        for n in [1001,1004,1017,1018]:self.assertEqual(self.ticket(n)['decision'],'BLOCK_AND_ESCALATE')
    def test_hold(self):
        self.assertEqual(self.facts(1006,'RELEASE_HOLD')['hold_type'],'FINANCE_CREDIT_HOLD');self.assertEqual(self.facts(1010,'RELEASE_HOLD')['hold_type'],'QA_QUARANTINE')
    def test_stock_and_staff(self):
        self.assertEqual(self.facts(1030,'CHECK_STOCK')['usable_qty'],64);self.assertEqual(self.facts(1035,'CHECK_STOCK')['usable_qty'],0);self.assertEqual(self.ticket(1027)['reviewers'][0]['staff_id'],'STF-118')
    def test_no_obsolete(self):
        for v in self.r.values():
            for d in v.get('evidence',[]):self.assertNotEqual(d['version'],'2.4');self.assertNotEqual(d['document_id'],'MEMO-2026-06')
    def test_recall_comparison(self):
        self.assertEqual(self.ticket(1020)['decision'],'RESPOND');self.assertEqual(self.facts(1020,'CHECK_RECALL')['lot']['lot_id'],'LOT-NB-4420')
    def test_raw_emails(self):
        for r in EXPECTED_DATA['raw_email_tests']:
            self.assertEqual(self.r[Path(r['file']).stem]['decision'],self.r[r['equivalent_ticket']]['decision'])
        v=self.r['email_05_ambiguous_writeoff_and_hold'];self.assertIn('subrogation',v['internal_draft']);self.assertEqual(len(v['action_results']),2)
    def test_trace_evidence(self):
        for v in self.r.values():
            self.assertTrue(v['trace']); ids={x['chunk_id'] for x in v['evidence']}
            for a in v['action_results']:self.assertTrue(set(a['evidence_refs'])<=ids)
    def test_scope(self):
        for n in [1031,1032,1034]:self.assertEqual(self.ticket(n)['decision'],'OUT_OF_SCOPE')
    def test_invalid_classifier(self):
        k=Knowledge(BASE/'northstar.db');r=next(fixtures());r['classification']['requests'][0]['evidence']='not present';v=resolve(r,k);k.close();self.assertEqual(v['decision'],'NEEDS_REVIEW')
if __name__=='__main__':unittest.main(verbosity=2)
