"""Evaluate existing actual model runs; never supplies gold labels to classifier."""
import argparse,json,csv,statistics,math
from pathlib import Path
BASE=Path(__file__).resolve().parent
def evaluate(results,gold):
 byid={}
 for r in results:
  if r['source_id'] in byid: raise ValueError('duplicate result: '+r['source_id'])
  byid[r['source_id']]=r
 if set(byid)-set(gold): raise ValueError('unknown source IDs')
 rows=[]
 for k,g in gold.items():
  r=byid.get(k,{}); c=r.get('classification',{}); ok=r.get('status')=='CLASSIFIED'; a={x['action'] for x in c.get('requests',[])}; expected=set(g['actions']); risk={x['flag'] for x in c.get('risk_signals',[])}; required=set(g['required_risk_signals']); lit=r.get('literal_extraction',{}); found=lit.get('ids',{}); cl=c.get('claims',[])
  row={'source_id':k,'status':r.get('status','NOT_RUN'),'category_ok':ok and c.get('primary_category')==g['primary_category'],'actions_exact':ok and a==expected,'action_tp':len(a&expected) if ok else 0,'action_fp':len(a-expected) if ok else 0,'action_fn':len(expected-a) if ok else len(expected),'ids_ok':all(set(found.get(x,[]))==set(y) for x,y in g['ids'].items()) and 'ids' in lit,'amounts_ok':set(lit.get('amount_mentions',[]))==set(g['amount_mentions']) and 'amount_mentions' in lit,'risk_required':len(required),'risk_found':len(required&risk) if ok else 0,'claims_required':len(g['required_claims']),'claims_found':sum(any(v['kind']==kind and phrase.lower() in v['text'].lower() for v in cl) for kind,phrase in g['required_claims'].items()) if ok else 0,'latency_ms':r.get('latency_ms'),'execution_blocked':r.get('execution_allowed') is False,'expected_actions':';'.join(sorted(expected)),'predicted_actions':';'.join(sorted(a))}
  row['pass']=all(row[x] for x in ('category_ok','actions_exact','ids_ok','amounts_ok','execution_blocked')) and row['risk_found']==row['risk_required'] and row['claims_found']==row['claims_required'];rows.append(row)
 return rows
def summary(rows):
 n=len(rows); s=lambda k:sum(r[k] for r in rows); ratio=lambda a,b:round(a/b,4) if b else None
 lat=sorted(r['latency_ms'] for r in rows if r['latency_ms'] is not None and r['status']=='CLASSIFIED');tp,fp,fn=(s(x) for x in ('action_tp','action_fp','action_fn'))
 return {'expected':n,'classified':sum(r['status']=='CLASSIFIED' for r in rows),'category_accuracy':ratio(s('category_ok'),n),'exact_action_accuracy':ratio(s('actions_exact'),n),'action_micro_f1':ratio(2*tp,2*tp+fp+fn),'identifier_exact_accuracy':ratio(s('ids_ok'),n),'amount_exact_accuracy':ratio(s('amounts_ok'),n),'required_risk_recall':ratio(s('risk_found'),s('risk_required')),'key_claim_recall':ratio(s('claims_found'),s('claims_required')),'all_checks_passed':s('pass'),'p95_classified_latency_ms':lat[math.ceil(.95*len(lat))-1] if lat else None}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--results',default='classification_results.jsonl');p.add_argument('--out',default='benchmark.csv');a=p.parse_args(); rows=evaluate([json.loads(x) for x in Path(a.results).read_text().splitlines() if x.strip()],json.loads((BASE/'classification_gold.json').read_text()));
 with open(a.out,'w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 print(json.dumps({'35_tickets':summary([r for r in rows if r['source_id'].startswith('TKT-')]),'5_emails':summary([r for r in rows if r['source_id'].startswith('email_')])},indent=2))
