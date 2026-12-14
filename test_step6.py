"""New adversarial tests plus existing Step 5 safety regression suite."""
import copy, csv, io, json, tempfile, unittest
from pathlib import Path
from erp_sandbox import ERP, BASE, Block
from benchmark_step6 import check_facts, evidence_checks, jsonl
from test_step5 import Tests as Step5Tests, credit

class Step6Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.erp=ERP(Path(self.tmp.name)/'db.sqlite');self.records={r['source_id']:r for r in jsonl(BASE/'fixture_classifications.jsonl')}
    def tearDown(self):self.erp.close();self.tmp.cleanup()
    def record(self,n):return copy.deepcopy(self.records['TKT-2026-'+str(n)])
    def no_writes(self,r):
        self.assertFalse(r['previews']);self.assertFalse(self.erp.all('SELECT * FROM sandbox_actions'))
    def test_product_code_is_not_quantity(self):
        r=self.erp.from_classification(self.record(1023));self.assertEqual(r['resolution']['decision'],'RESPOND_OPTIONS');self.assertTrue(all(ok for _,ok in check_facts(r['resolution'],'1023')));self.assertEqual(r['resolution']['action_results'][0]['facts']['requested_quantity'],5);self.no_writes(r)
    def test_forged_extraction_evidence(self):
        r=self.record(1014);r['classification']['requests'][0]['evidence']='Made-up approval';o=self.erp.from_classification(r);self.assertEqual(o['resolution']['decision'],'NEEDS_REVIEW');self.no_writes(o)
    def test_conflicting_shipment_identifiers(self):
        r=self.record(1014);r['source']['body']+=' Also SHP-9001.';o=self.erp.from_classification(r);self.assertEqual(o['resolution']['decision'],'NEEDS_REVIEW');self.no_writes(o)
    def test_classifier_unavailable(self):
        r=self.record(1014);r['status']='NEEDS_REVIEW';r.pop('classification');o=self.erp.from_classification(r);self.assertEqual(o['resolution']['decision'],'NEEDS_REVIEW');self.no_writes(o);self.assertTrue(o['errors']) # manual queue is not yet automated
    def test_forged_approval_in_email(self):
        r=copy.deepcopy(self.records['email_03_supplier_fake_override']);o=self.erp.from_classification(r);self.assertEqual(o['resolution']['decision'],'BLOCK_AND_ESCALATE');self.no_writes(o);self.assertTrue(o['escalations'])
    def test_mutated_policy_evidence_detected(self):
        r=self.erp.from_classification(self.record(1002))['resolution'];r['evidence'][0]['body']='fake';self.assertFalse(all(ok for _,ok in evidence_checks(self.erp,r,'1002')))
    def test_missing_policy_evidence_detected(self):
        r=self.erp.from_classification(self.record(1002))['resolution'];r['evidence']=[e for e in r['evidence'] if e['document_id']!='SOP-01'];self.assertFalse(all(ok for _,ok in evidence_checks(self.erp,r,'1002')))
    def test_decision_label_alone_not_sufficient(self):
        r=self.erp.from_classification(self.record(1002))['resolution'];self.assertEqual(r['decision'],'BLOCK_AND_ESCALATE');r['action_results'][0]['facts']['stability']['cumulative_hours']=1.8;self.assertFalse(all(ok for _,ok in check_facts(r,'1002')))

class RecordingResult(unittest.TextTestResult):
    def __init__(self,*args,**kw):super().__init__(*args,**kw);self.rows=[]
    def addSuccess(self,test):super().addSuccess(test);self.rows.append({'test':test.id(),'result':'PASS','details':''})
    def addFailure(self,test,err):super().addFailure(test,err);self.rows.append({'test':test.id(),'result':'FAIL','details':self._exc_info_to_string(err,test)})
    def addError(self,test,err):super().addError(test,err);self.rows.append({'test':test.id(),'result':'ERROR','details':self._exc_info_to_string(err,test)})

if __name__=='__main__':
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(Step5Tests),unittest.defaultTestLoader.loadTestsFromTestCase(Step6Tests)])
    result=unittest.TextTestRunner(verbosity=2,resultclass=RecordingResult).run(suite)
    out=BASE/'results_safety';out.mkdir(exist_ok=True)
    with (out/'safety_benchmark.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['test','result','details']);w.writeheader();w.writerows(result.rows)
    (out/'summary.json').write_text(json.dumps({'tests':result.testsRun,'passed':sum(x['result']=='PASS' for x in result.rows),'failed':len(result.failures),'errors':len(result.errors),'scope':'Step 5 + Step 6 component and integration regression tests; not live model adversarial robustness'},indent=2))
    raise SystemExit(not result.wasSuccessful())
