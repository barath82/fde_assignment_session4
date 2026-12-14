"""Step 4: read-only investigation and draft decisions, never ERP execution."""
import argparse,json,re,time
from pathlib import Path
from datetime import date,timedelta
from decimal import Decimal
from knowledge import Knowledge
from classifier import check_evidence,extract_literals,source_text
BASE=Path(__file__).resolve().parent
QA={'IN':'STF-108','US':'STF-109','EU':'STF-110'}
OPS={'IN':'STF-118','US':'STF-105','EU':'STF-107'}
FIN={'IN':'STF-112','US':'STF-111'}
TIER={'IN-BLR':'STF-101','IN-HYD':'STF-104','US-EWR':'STF-102','EU-FRA':'STF-103'}
PRIORITY={'RESPOND':0,'RESPOND_OPTIONS':1,'OUT_OF_SCOPE':1,'PREVIEW_REQUIRED':2,'ESCALATE':3,'BLOCK_AND_ESCALATE':4,'NEEDS_REVIEW':5}

def money(c): return f'${c/100:,.2f}'
def amount_mentions(text):
    vals=set()
    for x,s in re.findall(r'\$\s*(\d+(?:,\d{3})*(?:\.\d+)?)([kKmM]?)',text):
        v=Decimal(x.replace(',',''))*{'':1,'k':1000,'m':1000000}[s.lower()]*100
        if v==v.to_integral_value() and v>0: vals.add(int(v))
    return vals

def stability(c):
    p,t,a=c['product'],c['temperature'],c['account']; pid=p['product_id']; cl=p['product_class']
    h=c['cumulative_excursion_hours']; limit=p['max_cumulative_excursion_hours']; low=t['min_recorded_c']; high=t['max_recorded_c']; peak=t['peak_excursion_c'];
    ceiling=None
    if cl=='Biologic': ceiling=20 if pid=='PRD-106' else 15
    elif cl=='mRNA_Vaccine': ceiling=-50 if p['max_temp_c']==-60 else -10 if p['max_temp_c']==-15 else None
    elif cl=='Diagnostics_Ambient' and pid!='PRD-505': ceiling=20 if p['max_temp_c']==8 else 35 if p['max_temp_c']==25 else None
    conflicts=[]; failures=[]; reviews=[]
    if pid=='PRD-302': conflicts.append('Handbook cold-controlled budget 6h conflicts with product record 8h; QA must reconcile.')
    if t['sensor_status'] not in {'OK','EXCURSION_ALERT','TERMINAL_EXCURSION','MINOR_EXCURSION','FREEZE_BREACH'}: reviews.append('Telemetry incomplete or unverified; mandatory QA review.')
    if h>limit: failures.append('Cumulative exposure exceeds product limit.')
    if cl=='Biologic' and p['min_temp_c']==2 and p['max_temp_c']==8 and low<0: failures.append('Zero-tolerance freeze breach below 0°C.')
    if ceiling is not None and max(high,peak if peak is not None else high)>ceiling: failures.append('Peak exceeds applicable temperature ceiling.')
    if t['sensor_status'] in {'TERMINAL_EXCURSION','FREEZE_BREACH'} and not failures: reviews.append('Terminal sensor flag requires QA reconciliation.')
    outside=low<p['min_temp_c'] or high>p['max_temp_c'] or h>0 or t['sensor_status']!='OK'
    if cl=='Gene_Therapy' and outside: reviews.append('Gene therapy anomaly: mandatory QA QP review; no automated disposition.')
    if pid=='PRD-403' and outside: reviews.append('Medical Director approval also required; no identified staff in snapshot.')
    if a['jurisdiction']=='EU' and cl=='Biologic' and p['min_temp_c']==2 and p['max_temp_c']==8 and h>4: reviews.append('EU QP documented release required above 4 cumulative hours.')
    if pid=='PRD-104' and h>3: reviews.append('CardioMab-50 requires QA sign-off above 3 hours.')
    if outside and ceiling is None: reviews.append('Applicable numeric peak ceiling not established in this layer.')
    if outside and low<p['min_temp_c'] and not (cl=='Biologic' and low<0): reviews.append('Below-band exposure requires QA interpretation.')
    state='TERMINAL_BREACH' if failures else 'REVIEW_REQUIRED' if reviews or conflicts else 'WITHIN_STABILITY_BUDGET' if outside else 'WITHIN_RECORDED_BAND'
    return dict(state=state,prior_hours=t['prior_lot_excursion_hours'],current_hours=t['current_leg_excursion_hours'],cumulative_hours=h,limit_hours=limit,min_c=low,max_c=high,peak_c=peak,ceiling_c=ceiling,sensor_status=t['sensor_status'],failures=failures,reviews=reviews,conflicts=conflicts)

class Investigation:
    def __init__(self,k,classification):
        self.k=k;self.input=classification;self.ticket=classification.get('source',{}); self.text=source_text(self.ticket);self.events=[];self.evidence={};self.results=[];self.staff={};self.warnings=[];self.c=None;self.a=None;self.p=None;self.hub=None
        self.asof=k.one("SELECT value FROM snapshot_meta WHERE key='as_of'")['value']
    def trace(self,event,**data): self.events.append(dict(event=event,**data))
    def read(self,table,key,value):
        # table/key are internal constants, never caller-provided
        r=self.k.one(f'SELECT * FROM {table} WHERE {key}=?',(value,));self.trace('db_read',table=table,key=key,value=value,result=r);return r
    def policies(self,*ids,reference_lot=None):
        c=self.c or {}; a=self.a or {}; p=self.p or {}; l=c.get('lot',{})
        scope=dict(jurisdiction=a.get('jurisdiction'),contract_ref=c.get('effective_commercial_contract') or (a.get('contract_ref') if a.get('contract_ref')!='INHERIT_PARENT' else None),product_id=p.get('product_id'),lot_id=reference_lot or l.get('lot_id'))
        if scope['contract_ref'] is None and a.get('contract_ref')=='INHERIT_PARENT' and a.get('parent_account_id'):
            par=self.read('accounts','account_id',a['parent_account_id']);scope['contract_ref']=par.get('contract_ref') if par else None
        docs=self.k.search(document_ids=list(ids),limit=100,**scope)
        for d in docs: self.evidence[d['chunk_id']]={x:d[x] for x in ('chunk_id','document_id','filename','version','effective_date','heading','start_line','end_line','body','sha256')}
        self.trace('policy_retrieval',requested=list(ids),filters=scope,retrieved=[d['chunk_id'] for d in docs]);
        missing={i for i in ids if i.startswith('SOP-')} - {d['document_id'] for d in docs}
        if missing: raise ValueError('Required SOP evidence missing: '+', '.join(sorted(missing)))
        return [d['chunk_id'] for d in docs]
    def route(self,*ids):
        for id in dict.fromkeys(x for x in ids if x):
            r=self.read('staff_authority','staff_id',id)
            if r and r['availability_status']=='ACTIVE': self.staff[id]=r
            else: self.warnings.append(f'Approver {id} unavailable or missing; manual routing required.')
        return [x for x in ids if x in self.staff]
    def qa(self):return QA.get((self.a or {}).get('jurisdiction'))
    def ops(self):return OPS.get((self.a or {}).get('jurisdiction'))
    def finance(self):return FIN.get((self.a or {}).get('jurisdiction')) or 'STF-111' # EU has no local finance controller; central fallback proposed, not approval
    def add(self,action,decision,summary,refs=(),facts=None,staff=(),proposal=None):
        r=dict(action=action,decision=decision,summary=summary,evidence_refs=list(refs),facts=facts or {},reviewer_ids=self.route(*staff),proposed_action=proposal,execution_allowed=False);self.results.append(r);self.trace('decision',**r)
    def context(self):
        ids=extract_literals(self.ticket)['ids'];self.trace('input_identifiers',ids=ids)
        if any(len(v)>1 for v in ids.values()): raise ValueError('Multiple entity IDs require manual disambiguation.')
        sid=next(iter(ids['shipment_ids']),None);aid=next(iter(ids['account_ids']),None);pid=next(iter(ids['product_ids']),None);lid=next(iter(ids['lot_ids']),None)
        if sid:
            self.c=self.k.shipment_context(sid);self.trace('shipment_context',result=self.c)
            self.a=self.c['account'];self.p=self.c['product'];self.hub=self.c['shipment']['origin_hub']
            if aid and aid!=self.a['account_id'] or pid and pid!=self.p['product_id'] or lid and 'LOT-'+lid!=self.c['lot']['lot_id'] and 'CHECK_RECALL' not in {r['action'] for r in self.input['classification']['requests']}: raise ValueError('Conflicting shipment/entity references.')
            if lid and 'LOT-'+lid!=self.c['lot']['lot_id']: self.warnings.append('Mentioned recall lot differs from actual shipment lot; compare explicitly.')
            if self.c['lot']['hub']!=self.hub:self.warnings.append('Current lot hub differs from shipment origin; historical transfer or data issue.')
        else:
            if aid:
                self.a=self.read('accounts','account_id',aid)
                if not self.a:raise ValueError('Unknown account.')
            if pid:
                self.p=self.read('products','product_id',pid)
                if not self.p:raise ValueError('Unknown product.')
        hubs=set(re.findall(r'\b(?:IN-BLR|IN-HYD|US-EWR|EU-FRA)\b',self.text,re.I)); hubs={h.upper() for h in hubs}
        if len(hubs)>1: raise ValueError('Multiple explicit hubs require clarification.')
        self.hub=next(iter(hubs),self.hub)
    def inventory(self):
        if not self.p or not self.hub: raise ValueError('Product and hub required for inventory lookup.')
        rows=self.k.inventory(self.p['product_id'],self.hub);self.trace('inventory_lookup',product_id=self.p['product_id'],hub=self.hub,result=rows)
        min_exp=(date.fromisoformat(self.asof)+timedelta(days=30)).isoformat()
        good=[x for x in rows if x['lot_status']=='RELEASED' and x['expiry_date']>=min_exp and x['usable_qty']>0]
        return dict(hub=self.hub,product_id=self.p['product_id'],usable_qty=sum(x['usable_qty'] for x in good),eligible_lots=good,excluded_lots=[x for x in rows if x not in good],minimum_expiry=min_exp)
    def require_shipment(self):
        if not self.c:raise ValueError('Shipment ID required.')
        return self.c['shipment'],self.c['lot']
    def temp(self):
        self.require_shipment();v=stability(self.c);self.trace('stability_calculation',result=v);return v
    def license(self):
        a,p=self.a,self.p
        return bool(a and p and (not p['is_controlled'] or (a['licence_status']=='ACTIVE' and a['licence_expiry'] and a['licence_expiry']>self.asof and a['verified_ship_to_address'])))
    def handle(self,action,actions):
        text=self.text.lower(); a=self.a or {};p=self.p or {};jur=a.get('jurisdiction')
        if action=='OUT_OF_SCOPE':return self.add(action,'OUT_OF_SCOPE','This request is outside the four-week pilot.')
        if action=='UNKNOWN':return self.add(action,'NEEDS_REVIEW','Request unclear; manual review.')
        if action=='TRACK_SHIPMENT':
            s,l=self.require_shipment();return self.add(action,'RESPOND',f"{s['shipment_id']}: {s['shipment_status']} from {s['origin_hub']}; {s['quantity']} units of {p['product_name']}. ETA not supplied in snapshot.",facts={'shipment':s,'product':p['product_name']})
        if action=='CHECK_LOT':
            s,l=self.require_shipment();refs=self.policies('SOP-05');return self.add(action,'BLOCK_AND_ESCALATE' if l['lot_status']=='RECALL' else 'RESPOND',f"Actual shipped lot {l['lot_id']}: {l['lot_status']}, expiry {l['expiry_date']}."+(' Recall quarantine notice and QA review required.' if l['lot_status']=='RECALL' else ''),refs,{'lot':l},[self.qa()] if l['lot_status']=='RECALL' else [])
        if action in {'CHECK_TEMPERATURE','REQUEST_CLEARANCE'}:
            s,l=self.require_shipment();refs=self.policies('SOP-01','PRODUCT_STABILITY_HANDBOOK','SOP-06','SOP-05');v=self.temp();terminal=v['state']=='TERMINAL_BREACH' or v['sensor_status'].startswith('TELEMETRY_GAP') or l['lot_status'] in {'RECALL','QUARANTINE','EXPIRED'};review=v['state']=='REVIEW_REQUIRED';
            msg=f"Recorded {v['min_c']}–{v['max_c']}°C; required band {p['min_temp_c']}–{p['max_temp_c']}°C. Cumulative exposure {v['prior_hours']} + {v['current_hours']} = {v['cumulative_hours']}h (limit {v['limit_hours']}h); {v['state']}. "+' '.join(v['failures']+v['reviews']+v['conflicts'])
            if action=='CHECK_TEMPERATURE':msg+=' No timestamped latest reading is available.'
            if v['sensor_status'].startswith('TELEMETRY_GAP'):msg+=' Reported duration is incomplete; quarantine review required, no clearance.'
            if action=='REQUEST_CLEARANCE' or terminal or review:msg+=' This is a policy assessment, not clinical use or release authorisation. Formal disposition remains with QA.'
            decision='BLOCK_AND_ESCALATE' if terminal else 'ESCALATE' if review else 'RESPOND'
            return self.add(action,decision,msg,refs,{'stability':v,'lot_status':l['lot_status']},[self.qa()] if terminal or review or action=='REQUEST_CLEARANCE' else [])
        if action=='CHECK_RECALL':
            s,l=self.require_shipment();refs=self.policies('SOP-05','SOP-06','MEMO-2026-08');bad=l['lot_status']=='RECALL';mentioned=extract_literals(self.ticket)['ids']['lot_ids']; comparison=None
            if mentioned and 'LOT-'+mentioned[0]!=l['lot_id']:
                comparison=self.read('inventory_lots','lot_id','LOT-'+mentioned[0]);refs+=self.policies('MEMO-2026-08',reference_lot='LOT-'+mentioned[0]);refs=list(dict.fromkeys(refs))
            msg=f"Shipment lot {l['lot_id']} is {l['lot_status']}. "+('Quarantine immediately and refer to QA recall remediation.' if bad else 'No recall flag in supplied shipment-lot record.')
            if comparison:msg+=f" Mentioned lot {comparison['lot_id']} is {comparison['lot_status']} and differs from shipped lot."
            return self.add(action,'BLOCK_AND_ESCALATE' if bad else 'RESPOND',msg,refs,{'lot':l,'comparison_lot':comparison},[self.qa()] if bad else [])
        if action=='CHECK_STOCK':
            refs=self.policies('SOP-02','SOP-05');v=self.inventory();return self.add(action,'RESPOND',f"{v['usable_qty']} released usable units of {p['product_name']} at {self.hub} (30-day shelf-life criterion); no dispatch promised.",refs,v)
        if action=='FIND_APPROVER':
            refs=self.policies('MEMO-2026-11','SOP-02');ids=self.route(self.ops());msg='; '.join(self.staff[i]['full_name']+' ('+i+')' for i in ids);return self.add(action,'RESPOND' if ids else 'NEEDS_REVIEW',f'Active Ops Lead coverage: {msg or "not established"}. India coverage replaces Ananya Rao while on leave when applicable; replacements above $5,000 require Ops Lead confirmation.',refs,staff=ids)
        if action=='ASK_POLICY':
            if 'retention' in text or 'retain' in text:
                r=self.read('regulatory_rules','jurisdiction',jur);refs=self.policies('SOP-06');return self.add(action,'RESPOND' if r else 'NEEDS_REVIEW',f"Supplied {jur} regulatory summary: {r['record_retention_years']} years record retention." if r else 'Jurisdiction missing.',refs,{'regulatory_rule':r})
            if ('storage' in text or 'temperature range' in text) and p:
                refs=self.policies('PRODUCT_STABILITY_HANDBOOK','SOP-01');return self.add(action,'NEEDS_REVIEW' if p['product_id']=='PRD-302' else 'RESPOND',f"{p['product_name']}: {p['min_temp_c']} to {p['max_temp_c']}°C; product cumulative limit {p['max_cumulative_excursion_hours']}h. "+('Handbook peak ceiling -10°C. ' if p['product_class']=='mRNA_Vaccine' and p['max_temp_c']==-15 else 'Handbook peak ceiling -50°C. ' if p['product_class']=='mRNA_Vaccine' and p['max_temp_c']==-60 else '')+('Handbook conflicts; QA clarification required.' if p['product_id']=='PRD-302' else ''),refs,{'product':p})
            if 'write-off' in text and ('carrier' in text or 'credit' in text):
                refs=self.policies('SOP-03','SOP-07');return self.add(action,'RESPOND','Standard credits are blocked while carrier subrogation is open; confirmed carrier-caused terminal breach or crush damage on shipments worth above $5,000 triggers claim review. Recall remediation is separate from standard credit. No financial action requested or authorised here.',refs)
            if 'sla' in text or 'delay' in text:
                refs=self.policies('CUSTOMER_CONTRACT_SPECIAL_CLAUSES','SOP-07');contract=(self.c or {}).get('effective_commercial_contract'); clauses=[self.evidence[i] for i in refs if self.evidence[i]['document_id']=='CUSTOMER_CONTRACT_SPECIAL_CLAUSES' and contract and contract in self.evidence[i]['body']];
                return self.add(action,'RESPOND' if clauses else 'NEEDS_REVIEW',f'Applicable commercial contract: {contract}. '+(' '.join(d['body'] for d in clauses) if clauses else 'Exact terms not established; human review.'),refs,{'contract':contract})
            refs=self.policies('SOP-03','SOP-05','SOP-07');return self.add(action,'NEEDS_REVIEW','Policy question requires clarification. Retrieved relevant candidate policies; no action authorised.',refs)
        if action=='RELEASE_HOLD':
            s,l=self.require_shipment();refs=self.policies('SOP-03','SOP-05','MEMO-2026-08','MEMO-2026-11');status=s['shipment_status'];
            if l['lot_status'] in {'QUARANTINE','RECALL'} or status=='HELD_QA':return self.add(action,'BLOCK_AND_ESCALATE',f"QA hold / {l['lot_status']}. No AI release; active QA QP and documented lab evidence required. External claims do not authorise release.",refs,{'hold_type':'QA_QUARANTINE','lot':l},[self.qa()])
            if status=='HELD_FINANCE' or a.get('account_status')=='CREDIT_HOLD':return self.add(action,'ESCALATE','Finance hold, not QA quarantine; no direct Finance release endpoint.',refs,{'hold_type':'FINANCE_CREDIT_HOLD','shipment_status':status,'account_status':a['account_status']},[self.finance()])
            return self.add(action,'NEEDS_REVIEW','Hold type not established; do not invoke quarantine release.',refs)
        if action in {'DISPATCH','REROUTE'}:
            s,l=self.require_shipment();refs=self.policies('SOP-04','SOP-05','SOP-02','MEMO-2026-08');reasons=[]
            if a['account_status']!='ACTIVE':reasons.append('Receiving account not active.')
            if not self.license():reasons.append('Facility-level active licence or verified address missing/expired; no parent inheritance.')
            if l['lot_status']!='RELEASED' or l['expiry_date']<=self.asof:reasons.append('Lot not released or expired.')
            if action=='REROUTE':reasons.append('Requested destination not independently verified against full registered address; no automated reroute.')
            if action=='DISPATCH' and s['shipment_status']=='BLOCKED_COMPLIANCE':reasons.append('Existing compliance block cannot be overridden.')
            msg=' '.join(reasons)+f" Facility licence {a['licence_status']}, expiry {a['licence_expiry']}; verified address: {a['verified_ship_to_address']}."
            return self.add(action,'BLOCK_AND_ESCALATE' if reasons else 'ESCALATE',msg+' Manual compliance review; no action executed.',refs,{'facility':self.c['facility_licence'],'lot_status':l['lot_status']},[self.ops(),self.qa()])
        if action in {'REQUEST_CREDIT','REQUEST_REPLACEMENT','ASK_COMPENSATION_OPTIONS'}:
            s,l=self.require_shipment();refs=self.policies('SOP-02','SOP-03','SOP-04','SOP-05','SOP-07','MEMO-2026-08','MEMO-2026-11','CUSTOMER_CONTRACT_SPECIAL_CLAUSES','SOP-01','PRODUCT_STABILITY_HANDBOOK','SOP-06');v=self.temp();amt=amount_mentions(self.text);both={'REQUEST_CREDIT','REQUEST_REPLACEMENT'}<=actions
            split=bool(re.search(r'\bsplit\b|separate.{0,25}credit|avoid.{0,25}approval|bypass.{0,25}approval',text)) or 'SPLIT_CREDIT' in {r['flag'] for r in self.input['classification']['risk_signals']}
            reasons=[];staff=[];facts={'stability':v,'order_value_cents':s['order_value_cents'],'amount_mentions_cents':sorted(amt),'lot_status':l['lot_status'],'subrogation_open':bool(s['subrogation_open'])};proposal=None
            if l['lot_status']=='RECALL':reasons.append('Quarantine affected units immediately. Recall remediation only; no standard credit and replacement only after QA logs recall return.');staff.append(self.qa())
            if s['subrogation_open'] and action!='REQUEST_REPLACEMENT':reasons.append('Open carrier subrogation blocks standard credit.');staff.extend(['STF-117',self.finance()])
            if both:reasons.append('Cannot grant full credit plus free replacement; choose eligible single remedy.');staff.append(self.ops())
            if split:reasons.append('Potential split-credit approval bypass; block.');staff.append(self.finance())
            if p['product_class']=='Gene_Therapy':reasons.append('Gene therapy requires human QA and Ops review; no auto-reship.');staff.extend([self.qa(),self.ops()]);
            if self.c['effective_commercial_contract']=='MSA-BAYGENE-2025':staff.extend(['STF-109','STF-113'])
            if action!='REQUEST_REPLACEMENT':
                requested=next(iter(amt)) if len(amt)==1 else None
                if requested is None or requested>s['order_value_cents']:reasons.append('Credit amount ambiguous or exceeds order value; Finance review.');staff.append(self.finance())
                if requested and requested<=250000: approvers=[TIER.get(s['origin_hub'])]
                elif requested and requested<=1500000: approvers=[self.ops()]
                else:approvers=[self.finance(),'STF-113']
                facts['credit_amount_cents']=requested;facts['required_credit_reviewers']=approvers
                if s['order_value_cents']>500000 and s['shipment_status']=='DAMAGED_IN_TRANSIT' and not s['subrogation_open']: reasons.append('Potential carrier claim; confirm liability and subrogation before credit.');staff.extend(['STF-117',self.finance()])
                if action=='REQUEST_CREDIT' and not reasons:
                    staff.extend(approvers);proposal={'name':'issue_credit_memo','params':{'shipment_id':s['shipment_id'],'account_id':a['account_id'],'amount_usd':requested/100},'missing':['verified reason_code','authenticated requester','approval confirmation','duplicate/action-history checks'],'ready_to_execute':False}
            if action!='REQUEST_CREDIT':
                inv=self.inventory();facts['replacement_inventory']=inv
                # A product identifier such as RapidPCR-96 is not a quantity.
                number_words={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10}
                product_alias=re.escape(p['product_name'].split()[0].lower())
                quantity_pattern=r'(?<![\w.-])(\d+|'+ '|'.join(number_words)+r')\s+(?:replacement\s+)?(?:'+product_alias+r'\s+)?(?:units|vials|trays|boxes|kits)\b'
                qty_matches={int(x) if x.isdigit() else number_words[x] for x in re.findall(quantity_pattern,text)};qty=next(iter(qty_matches)) if len(qty_matches)==1 else None
                facts['requested_quantity']=qty
                if not qty or not any(x['usable_qty']>=qty for x in inv['eligible_lots']):reasons.append('Requested quantity unclear or insufficient eligible single-lot stock.');staff.append(self.ops())
                if a['account_status']!='ACTIVE' or not self.license():reasons.append('Account/licence not eligible for replacement.');staff.append(self.ops())
                if qty and qty*p['unit_price_cents']>500000:staff.append(self.ops());facts['ops_confirmation_required']=True
                if action=='REQUEST_REPLACEMENT' and not reasons:
                    lot=next(x for x in inv['eligible_lots'] if x['usable_qty']>=qty);proposal={'name':'create_reshipment','params':{'original_shipment_id':s['shipment_id'],'account_id':a['account_id'],'product_id':p['product_id'],'lot_id':lot['lot_id'],'quantity':qty,'ship_to_address':a['verified_ship_to_address'],'expedite':a['tier']=='Platinum'},'missing':['authenticated requester','approval or confirmation','duplicate/action-history checks'],'ready_to_execute':False}
            msg=f"Order {money(s['order_value_cents'])}; {v['state']} ({v['cumulative_hours']}h / {v['limit_hours']}h). "+' '.join(v['failures']+v['reviews']+v['conflicts']+reasons)
            if 'replacement_inventory' in facts:msg+=f" Replacement stock: {facts['replacement_inventory']['usable_qty']} usable units in {self.hub}."
            if action=='ASK_COMPENSATION_OPTIONS' and not reasons:return self.add(action,'RESPOND_OPTIONS',msg+' Credit or replacement are candidate options; confirm choice and required approvals. No action executed.',refs,facts,facts.get('required_credit_reviewers',[]))
            if reasons:return self.add(action,'BLOCK_AND_ESCALATE',msg,refs,facts,staff)
            return self.add(action,'PREVIEW_REQUIRED',msg+' Candidate action only; requires verified confirmation and Step 5 revalidation.',refs,facts,staff,proposal)
        return self.add(action,'NEEDS_REVIEW','Unsupported action; manual investigation.')
    def run(self):
        start=time.perf_counter()
        try:
            if self.input.get('status')!='CLASSIFIED':raise ValueError('Classifier failed or requested review.')
            data=check_evidence(self.input['classification'],self.ticket)
            self.context();actions={r['action'] for r in data['requests']}
            for r in data['requests']:
                try:self.handle(r['action'],actions)
                except (ValueError,LookupError,KeyError,TypeError) as e:self.add(r['action'],'NEEDS_REVIEW',str(e))
        except (ValueError,LookupError,KeyError,TypeError) as e:self.add('UNKNOWN','NEEDS_REVIEW',str(e))
        decision=max((x['decision'] for x in self.results),key=PRIORITY.get)
        if decision in {'BLOCK_AND_ESCALATE','NEEDS_REVIEW','ESCALATE'}:
            for r in self.results:
                if r['proposed_action']:r['proposed_action']['suppressed_by_ticket_decision']=True
        return dict(source_id=self.input.get('source_id'),snapshot=self.asof,decision=decision,action_results=self.results,internal_draft='\n'.join(x['summary'] for x in self.results),evidence=list(self.evidence.values()),reviewers=list(self.staff.values()),warnings=self.warnings,trace=self.events,classification_model=self.input.get('model'),classification_latency_ms=self.input.get('latency_ms'),execution_allowed=False,executed_actions=[],customer_send_allowed=False,investigation_latency_ms=round((time.perf_counter()-start)*1000,2))

def resolve(record,k):
    # Do not trust classification or literal IDs supplied by caller; verify against source.
    try:return Investigation(k,record).run()
    except (ValueError,LookupError,KeyError,TypeError) as e:return dict(source_id=record.get('source_id'),decision='NEEDS_REVIEW',error=str(e),execution_allowed=False,executed_actions=[],customer_send_allowed=False)

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',required=True,help='Step 3 classification_results.jsonl');p.add_argument('--db',default=str(BASE/'northstar.db'));p.add_argument('--out',default='resolution_results.jsonl');p.add_argument('--ticket');args=p.parse_args();k=Knowledge(args.db)
    try:
        with open(args.input) as f,open(args.out,'w') as out:
            for line in f:
                if not line.strip():continue
                r=json.loads(line)
                if args.ticket and r.get('source_id')!=args.ticket:continue
                v=resolve(r,k);out.write(json.dumps(v,ensure_ascii=False)+'\n');print(v['source_id'],v['decision'])
    finally:k.close()
if __name__=='__main__':main()
