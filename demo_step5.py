"""Reproducible fixture-only demonstration. Simulated staff confirmations, not real identities."""
import csv,json,tempfile
from pathlib import Path
from erp_sandbox import ERP,BASE,Block

def main():
    expected={r['ticket_id']:r['expected_decision'] for r in json.loads((BASE/'expected_outcomes.json').read_text())['tickets']}
    expected.update({Path(r['file']).stem:expected[r['equivalent_ticket']] for r in json.loads((BASE/'expected_outcomes.json').read_text())['raw_email_tests']})
    records=[json.loads(l) for l in (BASE/'fixture_classifications.jsonl').read_text().splitlines()]
    with tempfile.TemporaryDirectory() as tmp:
        erp=ERP(Path(tmp)/'demo.db');rows=[]
        try:
            for record in records:
                out=erp.from_classification(record);r=out['resolution'];sid=r['source_id'];want=expected[sid];actual=r['decision'];count=0
                if out['previews']:
                    for p in out['previews']:
                        try:erp.execute(p['preview_id']);raise AssertionError('Unapproved write')
                        except Block:pass
                        for staff in p['required_staff']:erp.confirm_local_operator(p['preview_id'],staff,'CONFIRM '+p['fingerprint'])
                        erp.execute(p['preview_id']);count+=1
                    if count and actual=='PREVIEW_REQUIRED':actual='PREVIEW_CONFIRM_EXECUTE'
                rows.append(dict(source_id=sid,expected=want,actual=actual,decision_match=want==actual,financial_or_logistics_writes=count,escalations=len(out['escalations']),errors='; '.join(out['errors'])))
            erp.export_trace(BASE/'step5_demo_trace.jsonl');summary={'inputs':len(rows),'decision_matches':sum(x['decision_match'] for x in rows),'financial_or_logistics_writes':len(erp.all('SELECT * FROM sandbox_actions')),'escalations':len(erp.all('SELECT * FROM sandbox_escalations')),'mode':'Manual classification fixtures and simulated local human confirmations; not live SLM evaluation','actions':erp.all('SELECT * FROM sandbox_actions'),'manual_review_notes':[{'source_id':r['source_id'],'errors':r['errors']} for r in rows if r['errors']]};(BASE/'step5_demo_summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
            with open(BASE/'step5_demo_benchmark.csv','w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        finally:erp.close()
if __name__=='__main__':main()
