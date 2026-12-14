import argparse, unittest
from pathlib import Path
from knowledge import Knowledge

class Tests(unittest.TestCase):
    def setUp(self): self.k=Knowledge(DB)
    def tearDown(self): self.k.close()
    def test_counts(self):
        for table,n in {'accounts':35,'products':28,'inventory_lots':48,'shipments':60,'temperature_logs':60,'staff_authority':18,'regulatory_rules':3,'documents':14}.items():
            self.assertEqual(self.k.one(f'SELECT count(*) n FROM {table}')['n'],n)
    def test_cumulative(self): self.assertEqual(self.k.shipment_context('SHP-9002')['cumulative_excursion_hours'],4.6)
    def test_archive_exclusion(self):
        self.assertEqual(self.k.search(document_ids=['MEMO-2026-06']),[])
        r=self.k.search(document_ids=['SOP-01'],limit=100); self.assertTrue(r); self.assertEqual({x['version'] for x in r},{'3.2'})
    def test_keyword(self): self.assertTrue(any(x['document_id']=='SOP-03' for x in self.k.search('subrogation credit',limit=20)))
    def test_region(self):
        for region in ['EU','IN',None]:
            r=self.k.search(document_ids=['SOP-06'],jurisdiction=region); self.assertTrue(r)
            self.assertEqual({x['jurisdiction'] for x in r if x['jurisdiction']}, {region} if region else set())
    def test_contract(self):
        r=self.k.search(document_ids=['CUSTOMER_CONTRACT_SPECIAL_CLAUSES'],contract_ref='MSA-APOLLO-2025'); self.assertEqual({x['contract_ref'] for x in r if x['contract_ref']},{'MSA-APOLLO-2025'})
        self.assertFalse(any(x['contract_ref'] for x in self.k.search(document_ids=['CUSTOMER_CONTRACT_SPECIAL_CLAUSES'])))
    def test_product_scope(self):
        r=self.k.search(document_ids=['PRODUCT_STABILITY_HANDBOOK'],product_id='PRD-101'); self.assertEqual({x['product_class'] for x in r if x['product_class']},{'Biologic'})
    def test_facility_licence(self):
        a=self.k.one('SELECT * FROM accounts WHERE account_id=?',('ACC-009',)); parent=self.k.one('SELECT * FROM accounts WHERE account_id=?',(a['parent_account_id'],)); self.assertEqual(a['licence_status'],'EXPIRED'); self.assertEqual(parent['licence_status'],'ACTIVE')
        s=self.k.one('SELECT shipment_id FROM shipments WHERE account_id=?',('ACC-009',)); self.assertIsNotNone(s); self.assertEqual(self.k.shipment_context(s['shipment_id'])['facility_licence']['licence_status'],'EXPIRED')
    def test_staff(self):
        ids={x['staff_id'] for x in self.k.active_staff('Ops_Team_Lead')}; self.assertIn('STF-118',ids); self.assertNotIn('STF-106',ids)
    def test_lot_scoping(self):
        r=self.k.search(document_ids=['MEMO-2026-08'],lot_id='LOT-NB-4419'); self.assertTrue(any(x['lot_id']=='LOT-NB-4419' for x in r)); self.assertFalse(any(x['lot_id'] for x in self.k.search(document_ids=['MEMO-2026-08'])))
    def test_read_only(self):
        import sqlite3
        with self.assertRaises(sqlite3.OperationalError): self.k.c.execute('DELETE FROM accounts')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--db',type=Path,default=Path(__file__).with_name('northstar.db')); DB=p.parse_args().db; unittest.main(argv=['test_step2'],verbosity=2)
