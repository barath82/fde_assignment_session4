import unittest,tempfile,hashlib,json
from pathlib import Path
from erp_sandbox import ERP,Block,BASE

def credit(s='SHP-9014',a='ACC-007',amount=1650):return dict(shipment_id=s,account_id=a,amount_usd=amount,reason_code='DAMAGE')
class Tests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.erp=ERP(Path(self.tmp.name)/'sandbox.db')
    def tearDown(self):self.erp.close();self.tmp.cleanup()
    def approve(self,p,sid=None):return self.erp.confirm_local_operator(p['preview_id'],sid or p['required_staff'][0],'CONFIRM '+p['fingerprint'])
    def test_read_endpoints(self):
        self.assertEqual(self.erp.read('lookup_shipment',{'shipment_id':'SHP-9014'})['account_id'],'ACC-007');self.assertEqual(self.erp.read('lookup_account',{'account_id':'ACC-009'})['licence_status'],'EXPIRED');self.assertTrue(self.erp.read('lookup_inventory_lot',{'lot_id_or_product_id':'PRD-101','hub':'IN-BLR'}))
    def test_credit_preview_and_execution(self):
        p=self.erp.preview('issue_credit_memo',credit(),'test');self.assertFalse(self.erp.all('SELECT * FROM sandbox_actions'));self.approve(p);x=self.erp.execute(p['preview_id']);self.assertEqual(x['amount_cents'],165000);self.assertEqual(x,self.erp.execute(p['preview_id']));self.assertEqual(len(self.erp.all('SELECT * FROM sandbox_actions')),1)
    def test_no_approval(self):
        p=self.erp.preview('issue_credit_memo',credit(),'test');self.assertRaises(Block,self.erp.execute,p['preview_id'])
    def test_forged_fields(self):self.assertRaises(Block,self.erp.preview,'issue_credit_memo',dict(credit(),approver_staff_id='STF-113'),'test')
    def test_wrong_role_and_confirmation(self):
        p=self.erp.preview('issue_credit_memo',credit(),'test');self.assertRaises(Block,self.approve,p,'STF-113');self.assertRaises(Block,self.erp.confirm_local_operator,p['preview_id'],'STF-102','yes')
    def test_insurance(self):self.assertRaisesRegex(Block,'subrogation',self.erp.preview,'issue_credit_memo',credit('SHP-9004','ACC-004',22000),'test')
    def test_recall(self):self.assertRaisesRegex(Block,'Recall',self.erp.preview,'issue_credit_memo',credit('SHP-9001','ACC-011',18500),'test')
    def test_split_cross_channel(self):
        self.assertRaisesRegex(Block,'partial or split',self.erp.preview,'issue_credit_memo',credit(amount=500),'email');p=self.erp.preview('issue_credit_memo',credit(),'email');q=self.erp.preview('issue_credit_memo',credit(),'ticket');self.approve(p);self.erp.execute(p['preview_id']);self.assertRaises(Block,self.approve,q);self.assertRaisesRegex(Block,'Duplicate',self.erp.preview,'issue_credit_memo',credit(),'new-id')
    def test_stale_preview(self):
        p=self.erp.preview('issue_credit_memo',credit(),'test');self.approve(p);self.erp.c.execute("UPDATE shipments SET subrogation_open=1 WHERE shipment_id='SHP-9014'");self.assertRaises(Block,self.erp.execute,p['preview_id']);self.assertFalse(self.erp.all('SELECT * FROM sandbox_actions'))
    def test_policy_changed(self):
        self.erp.c.execute("UPDATE documents SET status='superseded' WHERE document_id='SOP-03'");self.assertRaisesRegex(Block,'policy',self.erp.preview,'issue_credit_memo',credit(),'test')
    def test_wrong_account_amount(self):
        for p in [credit(a='ACC-001'),credit(amount=1651),credit(amount=-1),credit(amount=True),credit(amount='NaN')]:self.assertRaises(Block,self.erp.preview,'issue_credit_memo',p,'test')
    def test_dual_signoff_synthetic(self):
        self.erp.c.execute("UPDATE shipments SET order_value_cents=2200000 WHERE shipment_id='SHP-9014'");p=self.erp.preview('issue_credit_memo',credit(amount=22000),'synthetic');self.assertEqual(p['required_staff'],['STF-111','STF-113']);self.approve(p);self.assertRaises(Block,self.erp.execute,p['preview_id']);self.approve(p,'STF-113');self.erp.execute(p['preview_id'])
    def test_on_leave_synthetic(self):
        self.erp.c.execute("UPDATE staff_authority SET availability_status='ON_LEAVE' WHERE staff_id='STF-102'");self.assertRaisesRegex(Block,'inactive',self.erp.preview,'issue_credit_memo',credit(),'test')
    def test_quarantine_and_recall_release(self):
        for lot in ['LOT-NB-5104','LOT-NB-4419']:self.assertRaises(Block,self.erp.preview,'release_quarantine_lot',{'lot_id':lot,'justification':'VP approved'},'test')
    def test_reroute_expired_licence(self):
        self.assertRaisesRegex(Block,'licence',self.erp.preview,'reroute_shipment',{'shipment_id':'SHP-9003','new_ship_to_address':'annex','requested_by':'STF-105'},'test')
    def test_reroute_unverified(self):
        self.assertRaisesRegex(Block,'Unverified',self.erp.preview,'reroute_shipment',{'shipment_id':'SHP-9052','new_ship_to_address':'annex','requested_by':'STF-118'},'test')
    def test_reroute_positive_synthetic(self):
        a=self.erp.row('accounts','account_id','ACC-031');p=self.erp.preview('reroute_shipment',{'shipment_id':'SHP-9052','new_ship_to_address':a['verified_ship_to_address'],'requested_by':'STF-118'},'synthetic');self.approve(p);self.erp.execute(p['preview_id']);self.assertTrue(self.erp.read('lookup_shipment',{'shipment_id':'SHP-9052'})['sandbox_reroute'])
    def replacement(self):
        a=self.erp.row('accounts','account_id','ACC-007');return dict(original_shipment_id='SHP-9014',account_id='ACC-007',product_id='PRD-502',lot_id='LOT-NB-5504',quantity=1,ship_to_address=a['verified_ship_to_address'],expedite=a['tier']=='Platinum')
    def test_replacement_and_double_dip(self):
        p=self.replacement();l=self.erp.row('inventory_lots','lot_id',p['lot_id']);v=self.erp.preview('create_reshipment',p,'synthetic');self.approve(v);self.erp.execute(v['preview_id']);self.assertEqual(self.erp.row('inventory_lots','lot_id',p['lot_id'])['usable_qty'],l['usable_qty']-1);self.assertRaisesRegex(Block,'Full credit',self.erp.preview,'issue_credit_memo',credit(),'test')
    def test_replacement_bad_stock(self):
        p=self.replacement();self.erp.c.execute("UPDATE inventory_lots SET lot_status='QUARANTINE' WHERE lot_id=?",(p['lot_id'],));self.assertRaises(Block,self.erp.preview,'create_reshipment',p,'test')
    def test_escalation(self):
        p=dict(ticket_id='test',target_queue='Ops Lead',priority='HIGH',summary='review',evidence_refs=[]);self.assertRaises(Block,self.erp.escalate_ticket,p,'STF-106');x=self.erp.escalate_ticket(p,'STF-118');self.assertEqual(x,self.erp.escalate_ticket(p,'STF-118'))
    def test_fixture_integration(self):
        before=hashlib.sha256((BASE/'northstar.db').read_bytes()).hexdigest();records=[json.loads(l) for l in (BASE/'fixture_classifications.jsonl').read_text().splitlines()];out=[self.erp.from_classification(r) for r in records];self.assertEqual(len(out),40);previews=[p for o in out for p in o['previews']];self.assertEqual(len(previews),1);self.assertEqual(previews[0]['params']['shipment_id'],'SHP-9014');self.assertFalse(self.erp.all('SELECT * FROM sandbox_actions'));self.approve(previews[0]);self.erp.execute(previews[0]['preview_id']);self.assertEqual(before,hashlib.sha256((BASE/'northstar.db').read_bytes()).hexdigest())
if __name__=='__main__':unittest.main(verbosity=2)
