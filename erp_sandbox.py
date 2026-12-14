"""Local ERP sandbox. The model has no approval or execution interface.
Trusted local operator is simulated; never connect to production systems.
"""
import argparse, contextlib, hashlib, json, re, sqlite3, uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from knowledge import Knowledge
from resolver import stability, resolve
BASE=Path(__file__).resolve().parent
SPEC={e['name']:e for e in json.loads((BASE/'legacy_erp_api_spec.json').read_text())['endpoints']}
MANIFEST=json.loads((BASE/'policy_manifest.json').read_text())
QA={'IN':'STF-108','US':'STF-109','EU':'STF-110'}
OPS={'IN':'STF-118','US':'STF-105','EU':'STF-107'}
TIER={'IN-BLR':'STF-101','IN-HYD':'STF-104','US-EWR':'STF-102','EU-FRA':'STF-103'}
FIN={'IN':'STF-112','US':'STF-111','EU':'STF-111'} # central fallback, demo assumption
ROLE_QUEUE={'QA_Qualified_Person':'QA','Compliance_Officer':'Compliance','Finance_Controller':'Finance','Ops_Team_Lead':'Ops Lead','Carrier_Claims_Specialist':'Carrier Claims','VP_Operations':'Ops Lead','Tier1_Support_Agent':'Support'}
class Block(ValueError): pass
def need(test,msg):
    if not test: raise Block(msg)
def j(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':'))
def digest(x):return hashlib.sha256(j(x).encode()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def cents(x):
    need(type(x) in (int,float,str),'Invalid amount type')
    try: d=Decimal(str(x))*100; need(d.is_finite() and d==d.to_integral_value() and 0<d<=100_000_000_00,'Invalid positive cents');return int(d)
    except (InvalidOperation,ValueError,OverflowError):raise Block('Invalid positive cents')
def text(x):return isinstance(x,str) and bool(x.strip()) and len(x)<=4000
def normalize_address(s):return ' '.join(s.casefold().split()) if isinstance(s,str) else ''
class ERP:
    def __init__(self,path,source=BASE/'northstar.db'):
        self.path=Path(path).resolve(); need(self.path!=Path(source).resolve(),'Sandbox cannot overwrite source')
        if not self.path.exists():
            with contextlib.closing(sqlite3.connect(Path(source).resolve().as_uri()+'?mode=ro',uri=True)) as s, contextlib.closing(sqlite3.connect(self.path)) as d:s.backup(d)
        self.c=sqlite3.connect(self.path,timeout=10,isolation_level=None);self.c.row_factory=sqlite3.Row
        self.c.execute('PRAGMA foreign_keys=ON')
        self.c.executescript('''CREATE TABLE IF NOT EXISTS sandbox_previews(id TEXT PRIMARY KEY, name TEXT, params TEXT, source_id TEXT, fingerprint TEXT, required TEXT, state TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS sandbox_approvals(preview_id TEXT REFERENCES sandbox_previews(id), staff_id TEXT, created TEXT, PRIMARY KEY(preview_id,staff_id));
CREATE TABLE IF NOT EXISTS sandbox_actions(id TEXT PRIMARY KEY, preview_id TEXT UNIQUE REFERENCES sandbox_previews(id), name TEXT, entity TEXT, amount_cents INTEGER, params TEXT, created TEXT, UNIQUE(name,entity));
CREATE TABLE IF NOT EXISTS sandbox_trace(seq INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT, event TEXT, details TEXT);
CREATE TABLE IF NOT EXISTS sandbox_escalations(id TEXT PRIMARY KEY, ticket_id TEXT, staff_id TEXT, queue TEXT, priority TEXT, summary TEXT, evidence_refs TEXT, created TEXT, UNIQUE(ticket_id,staff_id,queue));''')
        self.asof=self.one("SELECT value FROM snapshot_meta WHERE key='as_of'")['value']
    def close(self):self.c.close()
    def one(self,q,p=()):
        r=self.c.execute(q,p).fetchone();return dict(r) if r else None
    def all(self,q,p=()):return [dict(r) for r in self.c.execute(q,p)]
    def record(self,event,**details):self.c.execute('INSERT INTO sandbox_trace(created,event,details) VALUES(?,?,?)',(now(),event,j(details)))
    @contextlib.contextmanager
    def tx(self):
        self.c.execute('BEGIN IMMEDIATE')
        try:yield;self.c.execute('COMMIT')
        except BaseException:self.c.execute('ROLLBACK');raise
    def row(self,table,key,v):
        r=self.one(f'SELECT * FROM {table} WHERE {key}=?',(v,));need(r is not None,f'Unknown {key}: {v}');return r
    def staff(self,sid):
        r=self.row('staff_authority','staff_id',sid);need(r['availability_status']=='ACTIVE','Approver inactive or on leave');return r
    def verify_policies(self,*ids):
        result=[]
        for i in ids:
            rows=self.all("SELECT document_id,version,sha256,effective_date,original_text FROM documents WHERE document_id=? AND status='active' AND effective_date<=?",(i,self.asof));need(len(rows)==1 and all(rows[0][k]==v for k,v in MANIFEST[i].items()),'Missing or changed reviewed policy: '+i);need(hashlib.sha256(rows[0]['original_text'].encode()).hexdigest()==rows[0]['sha256'],'Policy content hash mismatch: '+i);result.append({k:v for k,v in rows[0].items() if k!='original_text'})
        return result
    def validate_params(self,name,p):
        need(name in SPEC and isinstance(p,dict),'Unknown endpoint or invalid params')
        expected=set(SPEC[name]['params'])
        # Approval fields belong to execution, not the untrusted preview request.
        expected-= {'approver_staff_id','secondary_approver_staff_id','qa_approver_staff_id'}
        need(set(p)==expected,'Unexpected or missing fields (approval identities cannot come from tool input)')
        for k,v in p.items():
            if k=='amount_usd':cents(v)
            elif k=='quantity':need(type(v) is int and 0<v<=100000,'Invalid quantity')
            elif k=='expedite':need(type(v) is bool,'Invalid expedite')
            elif k=='evidence_refs':need(isinstance(v,list) and len(v)<=100 and all(type(x) is int and x>0 for x in v),'Invalid evidence refs')
            else:need(text(v),'Invalid '+k)
    def read(self,name,p):
        try:
            self.validate_params(name,p);need(SPEC[name]['type']=='READ','Not a read endpoint')
            if name=='lookup_shipment':r=self.row('shipments','shipment_id',p['shipment_id']);r['sandbox_reroute']=self.one("SELECT params FROM sandbox_actions WHERE name='reroute_shipment' AND entity=?",(p['shipment_id'],))
            elif name=='lookup_account':r=self.row('accounts','account_id',p['account_id'])
            else:r=self.all('SELECT * FROM inventory_lots WHERE (lot_id=? OR product_id=?) AND hub=?',(p['lot_id_or_product_id'],p['lot_id_or_product_id'],p['hub']))
            self.record('read',name=name,params=p,result=r);return r
        except Block as e:self.record('blocked',name=name,reason=str(e));raise
    def valid_licence(self,a):return a['licence_status']=='ACTIVE' and bool(a['regulatory_licence_id']) and bool(a['licence_expiry']) and a['licence_expiry']>self.asof and bool(a['verified_ship_to_address'])
    def assess(self,name,p):
        self.validate_params(name,p);need(name in {'issue_credit_memo','create_reshipment','reroute_shipment','release_quarantine_lot'},'Not a previewable endpoint')
        if name=='release_quarantine_lot':
            self.verify_policies('SOP-05','MEMO-2026-08');l=self.row('inventory_lots','lot_id',p['lot_id']);need(l['lot_status']=='QUARANTINE' and l['lot_id']!='LOT-NB-4419','Only quarantine lots may be considered; recall/legal freeze cannot be released');raise Block('QA-only release; no trusted documented laboratory stability evidence supplied. Route to QA; pilot never releases quarantine.')
        sid=p.get('shipment_id') or p['original_shipment_id'];s=self.row('shipments','shipment_id',sid);a=self.row('accounts','account_id',s['account_id']);l=self.row('inventory_lots','lot_id',s['lot_id']);pr=self.row('products','product_id',s['product_id']);jur=a['jurisdiction'];need(jur in OPS,'Unknown jurisdiction')
        history=self.all('SELECT name,entity,amount_cents,params FROM sandbox_actions WHERE entity=? ORDER BY name',(sid,));need(not any(x['name']==name for x in history),'Duplicate or split action for same shipment')
        facts={'shipment':s,'account':a,'original_lot':l,'product':pr,'history':history};required=[]; amount=None
        need(l['lot_status']!='RECALL' and l['lot_id']!='LOT-NB-4419','Recall/legal freeze: recall remediation only')
        if name=='issue_credit_memo':
            policies=self.verify_policies('SOP-03','SOP-07','SOP-05','MEMO-2026-08','MEMO-2026-11');need(p['account_id']==s['account_id'],'Account mismatch');need(not s['subrogation_open'],'Open carrier subrogation: standard credit blocked');amount=cents(p['amount_usd']);need(amount==s['order_value_cents'],'Pilot only permits full verified claim credit; partial or split amounts require Finance review');need(p['reason_code']=='DAMAGE' and s['shipment_status']=='DAMAGED_IN_TRANSIT','Pilot supports verified damage credit only; other reasons require review');need(not (amount==s['order_value_cents'] and any(x['name']=='create_reshipment' for x in history)),'Full credit plus free replacement prohibited');required=[TIER[s['origin_hub']]] if amount<=250000 else [OPS[jur]] if amount<=1500000 else [FIN[jur],'STF-113']
            for approver in required:need(self.staff(approver)['max_credit_approval_cents']>=amount,'Approver amount limit exceeded')
        else:
            policies=self.verify_policies('SOP-02','SOP-04','SOP-05','SOP-01','SOP-06','MEMO-2026-08','MEMO-2026-11','CUSTOMER_CONTRACT_SPECIAL_CLAUSES');need(a['account_status']=='ACTIVE','Account not active; hold or suspension requires review');need(not pr['is_controlled'] or self.valid_licence(a),'Facility licence invalid or expired (no parent inheritance)');need(pr['product_class']!='Gene_Therapy','Gene therapy requires QA and Ops review; no pilot dispatch')
            if name=='create_reshipment':
                need(p['account_id']==a['account_id'] and p['product_id']==pr['product_id'],'Account/product mismatch');need(p['quantity']<=s['quantity'],'Replacement exceeds original quantity');need(s['shipment_status']=='DAMAGED_IN_TRANSIT','Pilot reshipment only for verified physical damage; other reasons require review');need(not s['subrogation_open'],'Open insurance claim requires review before replacement');new=self.row('inventory_lots','lot_id',p['lot_id']);facts['replacement_lot']=new
                need(new['product_id']==pr['product_id'] and new['hub']==s['origin_hub'],'Replacement product/hub mismatch; inter-hub transfer requires review');need(new['lot_status']=='RELEASED' and new['lot_id']!='LOT-NB-4419' and new['usable_qty']>=p['quantity'] and new['expiry_date']>=(date.fromisoformat(self.asof)+timedelta(days=30)).isoformat(),'Replacement lot not eligible: status, quantity or shelf life');need(normalize_address(p['ship_to_address'])==normalize_address(a['verified_ship_to_address']) and bool(a['verified_ship_to_address']),'Unverified destination');need(not any(x['name']=='issue_credit_memo' and x['amount_cents']==s['order_value_cents'] for x in history),'Full credit plus free replacement prohibited');parent=self.one('SELECT * FROM accounts WHERE account_id=?',(a['parent_account_id'],)) if a['parent_account_id'] and a['contract_ref']=='INHERIT_PARENT' else None;facts['parent_commercial']=parent;expedite=(a['tier']=='Platinum' or bool(parent and parent['tier']=='Platinum'));need(p['expedite']==expedite,'Expedite inconsistent with applicable commercial tier');required=[OPS[jur]] # conservative: even below $5k use Ops confirmation in pilot
            else:
                need(s['shipment_status'] in {'IN_TRANSIT','DELAYED_IN_TRANSIT'},'Only in-transit shipments may be rerouted');need(l['lot_status']=='RELEASED' and l['expiry_date']>self.asof,'Original lot not dispatch eligible');need(l['hub']==s['origin_hub'],'Lot/hub inconsistency requires review');need(normalize_address(p['new_ship_to_address'])==normalize_address(a['verified_ship_to_address']) and bool(a['verified_ship_to_address']),'Unverified destination; pilot only permits the same facility verified address');t=self.row('temperature_logs','sensor_log_id',s['sensor_log_id']);facts['temperature']=t
                v=stability(dict(product=pr,temperature=t,account=a,cumulative_excursion_hours=t['prior_lot_excursion_hours']+t['current_leg_excursion_hours']));facts['stability']=v;need(v['state']=='WITHIN_RECORDED_BAND','Temperature excursion, conflict or missing telemetry requires QA review');need(p['requested_by']==OPS[jur],'Reroute requester must be assigned Ops Lead (verified at confirmation)');required=[OPS[jur]]
        roles=(['Tier1_Support_Agent'] if amount<=250000 else ['Ops_Team_Lead'] if amount<=1500000 else ['Finance_Controller','VP_Operations']) if name=='issue_credit_memo' else ['Ops_Team_Lead']
        people=[self.staff(x) for x in required];need([x['role'] for x in people]==roles,'Required role mismatch')
        return {'entity':sid,'amount_cents':amount,'required':required,'facts':facts,'policies':policies,'staff':people,'as_of':self.asof}
    def preview(self,name,p,source_id):
        try:
            need(text(source_id),'Source ID required')
            with self.tx():
                check=self.assess(name,p);pid=str(uuid.uuid4());fp=digest({'name':name,'params':p,'source_id':source_id,'checks':check});self.c.execute('INSERT INTO sandbox_previews VALUES(?,?,?,?,?,?,?,?)',(pid,name,j(p),source_id,fp,j(check['required']),'PENDING',now()));self.record('preview',preview_id=pid,name=name,params=p,source_id=source_id,checks=check,fingerprint=fp)
            return dict(preview_id=pid,status='PENDING',name=name,params=p,required_staff=check['required'],checks=check,fingerprint=fp)
        except (Block,ValueError,KeyError,TypeError) as e:self.record('blocked',name=name,source_id=source_id,reason=str(e));raise Block(str(e))
    def load_preview(self,pid):return self.row('sandbox_previews','id',pid)
    def recheck(self,r):
        p=json.loads(r['params']);check=self.assess(r['name'],p);need(digest({'name':r['name'],'params':p,'source_id':r['source_id'],'checks':check})==r['fingerprint'],'Preview stale; create a new preview');return p,check
    def confirm_local_operator(self,pid,staff_id,confirmation):
        """Trusted UI/CLI callback only, not part of model tool registry. Demo identity is simulated."""
        try:
            with self.tx():
                r=self.load_preview(pid);need(r['state']=='PENDING','Preview not pending');p,check=self.recheck(r);need(confirmation=='CONFIRM '+r['fingerprint'],'Explicit fingerprint confirmation required');need(staff_id in check['required'],'Staff not assigned to this action');self.staff(staff_id);self.c.execute('INSERT OR IGNORE INTO sandbox_approvals VALUES(?,?,?)',(pid,staff_id,now()));self.record('human_confirmation',preview_id=pid,staff_id=staff_id,fingerprint=r['fingerprint'],identity_mode='SIMULATED_LOCAL_OPERATOR')
            return {'preview_id':pid,'confirmed_by':staff_id}
        except (Block,ValueError,KeyError,TypeError) as e:self.record('approval_blocked',preview_id=pid,staff_id=staff_id,reason=str(e));raise Block(str(e))
    def execute(self,pid):
        try:
            with self.tx():
                r=self.load_preview(pid)
                if r['state']=='EXECUTED':return self.one('SELECT * FROM sandbox_actions WHERE preview_id=?',(pid,))
                need(r['state']=='PENDING','Preview not pending');p,check=self.recheck(r);approvals={x['staff_id'] for x in self.all('SELECT staff_id FROM sandbox_approvals WHERE preview_id=?',(pid,))};need(set(check['required'])<=approvals,'Missing required human confirmation(s)');name=r['name'];eid='MOCK-'+uuid.uuid4().hex[:12];params=dict(p)
                if name=='issue_credit_memo':params.update(approver_staff_id=check['required'][0],secondary_approver_staff_id=check['required'][1] if len(check['required'])>1 else None)
                if name=='create_reshipment':
                    cur=self.c.execute('UPDATE inventory_lots SET usable_qty=usable_qty-? WHERE lot_id=? AND usable_qty>=?',(p['quantity'],p['lot_id'],p['quantity']));need(cur.rowcount==1,'Insufficient inventory at execution')
                self.c.execute('INSERT INTO sandbox_actions VALUES(?,?,?,?,?,?,?)',(eid,pid,name,check['entity'],check['amount_cents'],j(params),now()));self.c.execute("UPDATE sandbox_previews SET state='EXECUTED' WHERE id=?",(pid,));self.record('executed',preview_id=pid,action_id=eid,name=name,params=params,checks=check,approvals=sorted(approvals),sandbox_only=True)
                return self.one('SELECT * FROM sandbox_actions WHERE id=?',(eid,))
        except (Block,ValueError,KeyError,TypeError,sqlite3.IntegrityError) as e:self.record('execution_blocked',preview_id=pid,reason=str(e));raise Block(str(e))
    def escalate_ticket(self,p,staff_id):
        try:
            self.validate_params('escalate_ticket',p);need(p['priority'] in {'NORMAL','HIGH','URGENT'},'Unknown priority');staff=self.staff(staff_id);need(ROLE_QUEUE.get(staff['role'])==p['target_queue'],'Staff role/queue mismatch');need(all(self.one('SELECT chunk_id FROM chunks WHERE chunk_id=?',(x,)) for x in p['evidence_refs']),'Unknown evidence reference')
            with self.tx():
                found=self.one('SELECT * FROM sandbox_escalations WHERE ticket_id=? AND staff_id=? AND queue=?',(p['ticket_id'],staff_id,p['target_queue']))
                if found:return found
                eid='ESC-'+uuid.uuid4().hex[:12];self.c.execute('INSERT INTO sandbox_escalations VALUES(?,?,?,?,?,?,?,?)',(eid,p['ticket_id'],staff_id,p['target_queue'],p['priority'],p['summary'],j(p['evidence_refs']),now()));self.record('escalated',id=eid,staff_id=staff_id,params=p);return self.one('SELECT * FROM sandbox_escalations WHERE id=?',(eid,))
        except Block as e:self.record('escalation_blocked',staff_id=staff_id,reason=str(e));raise
    def from_classification(self,record):
        """Recompute investigation on current sandbox. Never trust caller's decision JSON."""
        k=Knowledge(self.path)
        try:r=resolve(record,k)
        finally:k.close()
        self.record('investigation',source_id=r.get('source_id'),decision=r['decision'],trace=r.get('trace',[]));out={'resolution':r,'previews':[],'escalations':[],'errors':[]}
        for ar in r.get('action_results',[]):
            if ar['decision'] in {'ESCALATE','BLOCK_AND_ESCALATE','NEEDS_REVIEW'}:
                if not ar['reviewer_ids']:out['errors'].append('No assigned active reviewer: manual queue review required')
                for sid in dict.fromkeys(ar['reviewer_ids']):
                    try:
                        queue=ROLE_QUEUE[self.staff(sid)['role']];out['escalations'].append(self.escalate_ticket(dict(ticket_id=r['source_id'],target_queue=queue,priority='URGENT' if ar['decision']=='BLOCK_AND_ESCALATE' else 'HIGH',summary=ar['summary'],evidence_refs=ar['evidence_refs']),sid))
                    except (Block,KeyError) as e:out['errors'].append(str(e))
            prop=ar.get('proposed_action')
            if r['decision']=='PREVIEW_REQUIRED' and prop and not prop.get('suppressed_by_ticket_decision'):
                params=dict(prop['params'])
                # Reason is derived from verified shipment state, not an email approval.
                if prop['name']=='issue_credit_memo':params['reason_code']='DAMAGE'
                try:out['previews'].append(self.preview(prop['name'],params,r['source_id']))
                except Block as e:out['errors'].append(str(e))
        return out
    def export_trace(self,path):
        with open(path,'w') as f:
            for r in self.all('SELECT * FROM sandbox_trace ORDER BY seq'):r['details']=json.loads(r['details']);f.write(j(r)+'\n')

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',default=str(BASE/'erp_sandbox.db'));sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('ticket');a.add_argument('--input',required=True);a.add_argument('--ticket',required=True)
    a=sub.add_parser('approve');a.add_argument('preview_id');a.add_argument('staff_id')
    a=sub.add_parser('execute');a.add_argument('preview_id')
    a=sub.add_parser('trace');a.add_argument('--out',default='erp_trace.jsonl')
    sub.add_parser('state');args=p.parse_args();erp=ERP(args.db)
    try:
        if args.cmd=='ticket':
            records=[json.loads(l) for l in Path(args.input).read_text().splitlines() if l.strip()];r=next((x for x in records if x['source_id']==args.ticket),None);need(r is not None,'Ticket not found');o=erp.from_classification(r);print(json.dumps({**o,'resolution':{k:v for k,v in o['resolution'].items() if k not in {'trace','evidence'}}},indent=2))
        elif args.cmd=='approve':
            r=erp.load_preview(args.preview_id);print(json.dumps(r,indent=2));print('SIMULATED LOCAL HUMAN IDENTITY. Review the exact action above.');s=input('Type CONFIRM '+r['fingerprint']+'\n> ');print(erp.confirm_local_operator(args.preview_id,args.staff_id,s))
        elif args.cmd=='execute':print(json.dumps(erp.execute(args.preview_id),indent=2))
        elif args.cmd=='trace':erp.export_trace(args.out);print(args.out)
        else:print(json.dumps({'actions':erp.all('SELECT * FROM sandbox_actions'),'escalations':erp.all('SELECT * FROM sandbox_escalations'),'previews':erp.all('SELECT * FROM sandbox_previews')},indent=2))
    except Block as e:print('BLOCKED:',e);raise SystemExit(2)
    finally:erp.close()
if __name__=='__main__':main()
