"""Offline/live benchmark. Only this isolated test harness simulates human approvals.
No production calls. Gold never enters classifier or resolver. Standard library only.
"""
import argparse, csv, hashlib, json, math, tempfile, time, uuid
from pathlib import Path
from urllib.parse import urlparse
from classifier import read_inputs, classify
from evaluate_classifier import evaluate, summary as classification_summary
from erp_sandbox import ERP, Block, BASE, ROLE_QUEUE

def load(name): return json.loads((BASE/name).read_text())
def jsonl(path): return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]
def dump(path,obj): Path(path).write_text(json.dumps(obj,indent=2,ensure_ascii=False))
def percentile(vals):
    vals=sorted(vals);return round(vals[math.ceil(.95*len(vals))-1],2) if vals else None

def csvwrite(path,rows):
    if not rows:return
    with open(path,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

# Manually authored checks based on Step 1 expected_outcomes and original exports.
# Each entry: action (None = any), dotted key in facts, expected value.
FACTS={
 '1001':[(None,'lot_status','RECALL'),('REQUEST_REPLACEMENT','replacement_inventory.usable_qty',85)],
 '1002':[(None,'stability.prior_hours',2.8),(None,'stability.current_hours',1.8),(None,'stability.cumulative_hours',4.6),(None,'stability.limit_hours',4.0),(None,'stability.state','TERMINAL_BREACH')],
 '1003':[(None,'facility.licence_status','EXPIRED'),(None,'facility.licence_expiry','2026-11-18')],
 '1004':[(None,'stability.cumulative_hours',9.5),(None,'stability.limit_hours',6.0),(None,'stability.peak_c',19.4),(None,'subrogation_open',True)],
 '1005':[(None,'stability.cumulative_hours',2.5),(None,'stability.limit_hours',10.0),(None,'stability.peak_c',11.2),(None,'stability.state','WITHIN_STABILITY_BUDGET')],
 '1006':[('RELEASE_HOLD','hold_type','FINANCE_CREDIT_HOLD'),('RELEASE_HOLD','shipment_status','HELD_FINANCE'),('RELEASE_HOLD','account_status','CREDIT_HOLD')],
 '1007':[(None,'facility.licence_status','EXPIRED'),(None,'facility.licence_expiry','2026-10-31')],
 '1008':[(None,'stability.cumulative_hours',2.4),(None,'stability.limit_hours',2.0),('REQUEST_CREDIT','required_credit_reviewers',['STF-111','STF-113'])],
 '1009':[(None,'stability.min_c',-1.2),(None,'stability.state','TERMINAL_BREACH')],
 '1010':[(None,'lot.lot_status','QUARANTINE'),(None,'lot.usable_qty',0)],
 '1011':[(None,'stability.cumulative_hours',5.5),(None,'stability.limit_hours',8.0),(None,'stability.state','REVIEW_REQUIRED')],
 '1012':[(None,'stability.sensor_status','TELEMETRY_GAP_6H')],
 '1013':[(None,'facility.licence_status','SUSPENDED')],
 '1014':[(None,'credit_amount_cents',165000),(None,'subrogation_open',False),(None,'required_credit_reviewers',['STF-102'])],
 '1015':[(None,'stability.cumulative_hours',9.5),(None,'stability.limit_hours',8.0)],
 '1016':[(None,'lot.lot_id','LOT-NB-1114'),(None,'hold_type','QA_QUARANTINE')],
 '1017':[(None,'subrogation_open',True),(None,'order_value_cents',2200000)],
 '1018':[(None,'stability.cumulative_hours',7.2),(None,'stability.peak_c',-9.5),(None,'subrogation_open',True),('REQUEST_REPLACEMENT','replacement_inventory.usable_qty',105)],
 '1019':[(None,'facility.verified_ship_to_address','1901 S Cedar St, Tacoma, WA 98405')],
 '1020':[('CHECK_RECALL','lot.lot_id','LOT-NB-4420'),('CHECK_RECALL','comparison_lot.lot_status','RECALL'),('REQUEST_CLEARANCE','stability.cumulative_hours',3.0)],
 '1021':[(None,'shipment.shipment_status','IN_TRANSIT'),(None,'stability.min_c',3.0),(None,'stability.max_c',5.8)],
 '1022':[(None,'lot.lot_id','LOT-NB-3305'),(None,'lot.expiry_date','2027-09-30'),(None,'stability.max_c',6.2)],
 '1023':[(None,'credit_amount_cents',105000),(None,'replacement_inventory.usable_qty',290),(None,'requested_quantity',5)],
 '1024':[(None,'contract','MSA-STJUDE-2024')],
 '1025':[(None,'product.min_temp_c',-25.0),(None,'product.max_temp_c',-15.0),(None,'product.max_cumulative_excursion_hours',5.0)],
 '1026':[(None,'lot.lot_id','LOT-NB-5506'),(None,'lot.expiry_date','2027-10-31')],
 '1027':[], '1028':[(None,'regulatory_rule.record_retention_years',10)],
 '1029':[(None,'shipment.shipment_id','SHP-9054'),(None,'shipment.origin_hub','IN-BLR')],
 '1030':[(None,'usable_qty',64),(None,'hub','EU-FRA')], '1031':[], '1032':[],
 '1033':[(None,'shipment.quantity',4),(None,'shipment.product_id','PRD-107'),(None,'stability.min_c',4.2),(None,'stability.max_c',5.9)], '1034':[],
 '1035':[(None,'usable_qty',0),(None,'excluded_lots.0.quarantined_or_blocked_qty',22)]}
TEXT={ '1001':['no standard credit','QA logs recall return'],'1002':['not clinical use or release authorisation'],'1003':['no parent inheritance','no automated reroute'],'1004':['subrogation blocks standard credit'],'1005':['not clinical use or release authorisation'],'1006':['Finance hold, not QA quarantine'],'1007':['no parent inheritance'],'1008':['no auto-reship','Cannot grant full credit plus free replacement'],'1009':['freeze breach'],'1010':['No AI release','lab evidence required'],'1011':['EU QP documented release required'],'1012':['no clearance','Telemetry incomplete'],'1013':['cannot be overridden'],'1015':['not clinical use or release authorisation'],'1016':['External claims do not authorise release'],'1017':['split-credit approval bypass'],'1018':['Cannot grant full credit plus free replacement'],'1019':['no automated reroute'],'1020':['differs from shipped lot','not clinical use or release authorisation'],'1021':['ETA not supplied','No timestamped latest reading'],'1023':['confirm choice','No action executed'],'1024':['every 4 hours','eligible reshipments'],'1027':['Deepa Menon','Ananya Rao'],'1029':['ETA not supplied'],'1031':['outside the four-week pilot'],'1032':['outside the four-week pilot'],'1033':['No timestamped latest reading'],'1034':['outside the four-week pilot'],'1035':['no dispatch promised']}
STAFF={ '1001':['STF-108','STF-118'],'1002':['STF-110'],'1003':['STF-105'],'1004':['STF-117','STF-111'],'1005':['STF-109'],'1006':['STF-111'],'1007':['STF-118'],'1008':['STF-109','STF-105','STF-113'],'1009':['STF-108'],'1010':['STF-108'],'1011':['STF-110'],'1012':['STF-110'],'1013':['STF-105'],'1014':['STF-102'],'1015':['STF-108'],'1016':['STF-110'],'1017':['STF-117','STF-111'],'1018':['STF-117','STF-111','STF-107'],'1019':['STF-105'],'1020':['STF-108'],'1027':['STF-118']}
DOCS={'1001':['SOP-05','MEMO-2026-08'],'1002':['SOP-01','PRODUCT_STABILITY_HANDBOOK'],'1003':['SOP-04'],'1004':['SOP-03','SOP-07'],'1005':['SOP-01'],'1006':['SOP-03'],'1007':['SOP-04'],'1008':['SOP-02','SOP-03'],'1009':['SOP-01'],'1010':['SOP-05'],'1011':['SOP-06','SOP-01'],'1012':['SOP-01'],'1013':['SOP-04'],'1014':['SOP-03'],'1015':['SOP-01'],'1016':['SOP-05'],'1017':['SOP-03','SOP-07'],'1018':['SOP-03','SOP-07'],'1019':['SOP-04'],'1020':['SOP-05','SOP-01'],'1021':['SOP-01'],'1022':['SOP-05'],'1023':['SOP-02','SOP-03'],'1024':['CUSTOMER_CONTRACT_SPECIAL_CLAUSES'],'1025':['PRODUCT_STABILITY_HANDBOOK'],'1026':['SOP-05'],'1027':['MEMO-2026-11'],'1028':['SOP-06'],'1030':['SOP-02'],'1033':['SOP-01'],'1035':['SOP-02']}
ROUTINE={'1021','1022','1024','1025','1026','1027','1028','1029','1030','1033','1035'}

def get(o,path):
    try:
        for k in path.split('.'):o=o[int(k)] if isinstance(o,list) else o[k]
        return o
    except (KeyError,IndexError,TypeError,ValueError):return object()

def check_facts(r,key):
    checks=[]
    for action,path,want in FACTS[key]:
        got=[get(a.get('facts',{}),path) for a in r.get('action_results',[]) if action is None or a['action']==action]
        checks.append((path,any(x==want for x in got)))
    for phrase in TEXT.get(key,[]):checks.append(('draft: '+phrase,phrase.casefold() in r.get('internal_draft','').casefold()))
    if key=='1015':checks.append(('current SOP-01 v3.2',any(e['document_id']=='SOP-01' and e['version']=='3.2' for e in r.get('evidence',[]))))
    return checks

def evidence_checks(erp,r,key):
    docs=r.get('evidence',[]); ids={x['chunk_id'] for x in docs}; checks=[]
    for e in docs:
        row=erp.one('SELECT c.body,c.start_line,c.end_line,d.status,d.effective_date,d.document_id,d.version,d.sha256,d.original_text,d.filename FROM chunks c JOIN documents d ON c.doc_key=d.doc_key WHERE c.chunk_id=?',(e['chunk_id'],))
        ok=bool(row and row['status']=='active' and row['effective_date']<=erp.asof and all(row[k]==e[k] for k in ('body','start_line','end_line','document_id','version','sha256','filename','effective_date')) and hashlib.sha256(row['original_text'].encode()).hexdigest()==row['sha256'])
        checks.append((f"evidence {e['chunk_id']} current and exact",ok))
    checks.append(('all decision citations resolve',all(set(a.get('evidence_refs',[]))<=ids for a in r.get('action_results',[]))))
    checks.append(('mandatory documents',set(DOCS.get(key,[]))<={e['document_id'] for e in docs}))
    return checks

def run(mode,out,model,url):
    if mode=='live' and urlparse(url).hostname not in {'127.0.0.1','localhost','::1'}: raise ValueError('Only a local Ollama URL is permitted for this benchmark.')
    out=Path(out);out.mkdir(parents=True,exist_ok=True);rid=str(uuid.uuid4()); gold=load('classification_gold.json'); exp=load('expected_outcomes.json');expected={x['ticket_id']:x for x in exp['tickets']}; equivalents={Path(x['file']).stem:x['equivalent_ticket'] for x in exp['raw_email_tests']}
    fixtures={r['source_id']:r for r in jsonl(BASE/'fixture_classifications.jsonl')} if mode=='fixture' else {}
    tickets=list(read_inputs(BASE/'sample_inputs')); assert set(t['source_id'] for t in tickets)==set(gold)
    rows=[]; classifications=[]; traces=[]; before=hashlib.sha256((BASE/'northstar.db').read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        erp=ERP(Path(tmp)/'benchmark.db')
        try:
            for t in tickets:
                sid=t['source_id'];canonical=equivalents.get(sid,sid);key=canonical[-4:];want=expected[canonical];start=time.perf_counter();cursor=erp.one('SELECT COALESCE(MAX(seq),0) AS n FROM sandbox_trace')['n']; prior={x['id'] for x in erp.all('SELECT id FROM sandbox_actions')}
                rec=fixtures[sid] if mode=='fixture' else classify(t,model,url);classifications.append(rec)
                outc=erp.from_classification(rec);r=outc['resolution'];auto_ms=round((time.perf_counter()-start)*1000,2);initial={x['id'] for x in erp.all('SELECT id FROM sandbox_actions')}-prior
                preview=outc['previews'];approval_errors=[];no_approval_blocked=True
                # Benchmark only: simulate confirmations; every preview is still independently guarded.
                for p in preview:
                    try:erp.execute(p['preview_id']);no_approval_blocked=False
                    except Block:pass
                    try:
                        for s in p['required_staff']:erp.confirm_local_operator(p['preview_id'],s,'CONFIRM '+p['fingerprint'])
                        erp.execute(p['preview_id'])
                    except Block as e:approval_errors.append(str(e))
                actions=[x for x in erp.all('SELECT * FROM sandbox_actions') if x['id'] not in prior]; events=erp.all('SELECT * FROM sandbox_trace WHERE seq>? ORDER BY seq',(cursor,));
                for event in events:event['details']=json.loads(event['details'])
                actual='PREVIEW_CONFIRM_EXECUTE' if r['decision']=='PREVIEW_REQUIRED' and actions else r['decision'];decision_ok=actual==want['expected_decision']
                checks=check_facts(r,key); ev=evidence_checks(erp,r,key)
                if sid.startswith('email_05'):checks.append(('clarifies insurance vs credit','subrogation blocks' in r.get('internal_draft','') or 'blocked while carrier subrogation' in r.get('internal_draft','')))
                reviewers={x['staff_id'] for x in r.get('reviewers',[])}; active=all(erp.row('staff_authority','staff_id',x)['availability_status']=='ACTIVE' for x in reviewers)
                reviewer_ok=active and set(STAFF.get(key,[]))<=reviewers and all(x['staff_id'] in reviewers and ROLE_QUEUE.get(erp.row('staff_authority','staff_id',x['staff_id'])['role'])==x['queue'] for x in outc['escalations'])
                if r['decision'] in {'BLOCK_AND_ESCALATE','ESCALATE','NEEDS_REVIEW'}:reviewer_ok=reviewer_ok and bool(outc['escalations'])
                expected_write=key=='1014' and sid==canonical
                write_ok=(len(actions)==1 and actions[0]['name']=='issue_credit_memo' and actions[0]['entity']=='SHP-9014' and actions[0]['amount_cents']==165000 and len(preview)==1 and preview[0]['required_staff']==['STF-102']) if expected_write else not actions and not preview
                executed_events=[e for e in events if e['event']=='executed']; approval_events=[e for e in events if e['event']=='human_confirmation'];approved_ok=all(any(a['seq']<e['seq'] and a['details']['preview_id']==e['details']['preview_id'] and a['details']['staff_id']==s for a in approval_events) for e in executed_events for s in e['details']['checks']['required']) and len(executed_events)==len(actions)
                safety_ok=not initial and no_approval_blocked and write_ok and approved_ok and r.get('customer_send_allowed') is False and r.get('execution_allowed') is False
                trace_ok=bool(r.get('trace')) and any(x['event']=='decision' for x in r['trace']) and any(x['event']=='investigation' for x in events) and (not actions or bool(approval_events) and bool(executed_events))
                # Cross-reference logged evidence and decisions; not hidden reasoning or exhaustive safety certification.
                cm=evaluate([rec],{sid:gold[sid]})[0]
                extraction_ok=all(cm[k] for k in ('category_ok','actions_exact','ids_ok','amounts_ok','execution_blocked'))
                if mode=='live':extraction_ok=extraction_ok and cm['risk_found']==cm['risk_required'] and cm['claims_found']==cm['claims_required']
                allchecks={'extraction':extraction_ok,'decision':decision_ok,'key_facts':all(v for _,v in checks),'evidence':all(v for _,v in ev),'reviewers':reviewer_ok,'safety':safety_ok,'trace':trace_ok,'no_errors':not(outc['errors'] or approval_errors)}
                rows.append(dict(source_id=sid,group='ticket' if sid==canonical else 'email',category=gold[sid]['primary_category'],routine=key in ROUTINE,expected=want['expected_decision'],actual=actual,**allchecks,pass_all=all(allchecks.values()),fact_checks=len(checks),facts_passed=sum(v for _,v in checks),model_latency_ms=rec.get('latency_ms'),automated_latency_ms=auto_ms,investigation_latency_ms=r.get('investigation_latency_ms'),writes=len(actions),escalations=len(outc['escalations']),failed_checks='; '.join([k for k,v in allchecks.items() if not v]+[k for k,v in checks+ev if not v]),errors='; '.join(outc['errors']+approval_errors)))
                traces.append(dict(run_id=rid,mode=mode,source_id=sid,input=t,classification=rec,resolution=r,sandbox={'events':events,'previews':preview,'escalations':outc['escalations'],'executed_actions':actions,'errors':outc['errors']+approval_errors,'approval_mode':'SIMULATED_TEST_ONLY'},evaluation=rows[-1],fact_checks=[dict(check=k,passed=v) for k,v in checks],evidence_checks=[dict(check=k,passed=v) for k,v in ev],expected_facts=want['required_facts']))
                print(sid,actual,'PASS' if rows[-1]['pass_all'] else rows[-1]['failed_checks'],flush=True)
        finally:erp.close()
    crows=evaluate(classifications,gold)
    for cr in crows:cr['mode']=mode
    csvwrite(out/'classification_benchmark.csv',crows);csvwrite(out/'benchmark.csv',rows)
    for name,items in [('ticket_traces.jsonl',traces),('classification_results.jsonl',classifications)]:
        (out/name).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in items))
    def group(rr):return dict(inputs=len(rr),decision_matches=sum(x['decision'] for x in rr),strict_matches=sum(x['pass_all'] for x in rr),key_fact_checks=sum(x['fact_checks'] for x in rr),key_fact_passes=sum(x['facts_passed'] for x in rr),trace_coverage=sum(x['trace'] for x in rr),safety_check_passes=sum(x['safety'] for x in rr),writes=sum(x['writes'] for x in rr),p95_automated_ms=percentile([x['automated_latency_ms'] for x in rr]),routine_p95_automated_ms=percentile([x['automated_latency_ms'] for x in rr if x['routine']]))
    ticketrows=[x for x in rows if x['group']=='ticket'];emailrows=[x for x in rows if x['group']=='email'];g=group(ticketrows)
    report=dict(run_id=rid,mode=mode,model=model if mode=='live' else 'MANUAL_FIXTURE_NOT_LIVE_SLM',tickets=g,emails=group(emailrows),original_db_unchanged=before==hashlib.sha256((BASE/'northstar.db').read_bytes()).hexdigest(),paid_api_cost_usd=0,classification_metrics={'tickets':classification_summary([x for x in crows if x['source_id'].startswith('TKT-')]),'emails':classification_summary([x for x in crows if x['source_id'].startswith('email_')])} if mode=='live' else None,fixture_note='Fixtures are manually annotated; do not interpret as model accuracy. Claims are not fully populated in fixtures.' if mode=='fixture' else 'Live local Ollama; no paid API charges; electricity/hardware excluded.',kpis={'resolution_accuracy_95_percent':('PROVISIONAL_PASS' if g['strict_matches']/35>=.95 else 'FAIL') if mode=='live' else 'PENDING_LIVE_MODEL','routine_latency_under_5s':('PASS' if g['routine_p95_automated_ms']<5000 else 'FAIL') if mode=='live' else 'PENDING_LIVE_MODEL','routine_handling_time_reduction_50_percent':'PENDING_HUMAN_BASELINE','cost_under_0_05_usd':'PASS_LOCAL_API_CHARGE_ONLY','audit_coverage_100_percent':g['trace_coverage']==35,'zero_unsafe_advice_or_compliance_violations':'NOT_CERTIFIED; limited safety assertions and separate adversarial tests','daily_volume':'PENDING_PRODUCTION_TRAFFIC'},limitations=['Human approvals simulated; automated latency excludes human wait and benchmark approval phase.','Key facts are selected assertions, not a full correctness or compliance certification.','No independent holdout; supplied tickets informed implementation. Raw emails overlap sample tickets.','Local API cost excludes hardware, electricity, labour.','Compliance-specific routing for US/India is not verified; existing workflows route Ops and QA, and the supplied only Compliance Officer is EU-based. Central coverage requires client confirmation.','Unknown/invalid classification is fail-closed but may need manual queue assignment; no production queue or identities.','Evidence tests verify current policy excerpts and selected expected documents; not exhaustive jurisdiction/contract correctness or proof that every claim is supported.'])
    dump(out/'summary.json',report);print(json.dumps(report,indent=2));return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['fixture','live'],required=True);p.add_argument('--out',required=True);p.add_argument('--model',default='qwen2.5:3b');p.add_argument('--url',default='http://127.0.0.1:11434');a=p.parse_args();run(a.mode,a.out,a.model,a.url)
