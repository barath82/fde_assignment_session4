"""Read-only data access. Retrieval returns candidate evidence, never authorises actions."""
import re, sqlite3
from pathlib import Path

class Knowledge:
    def __init__(self,db):
        self.c=sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True)
        self.c.row_factory=sqlite3.Row
    def close(self): self.c.close()
    def one(self,sql,args=()):
        row=self.c.execute(sql,args).fetchone(); return dict(row) if row else None
    def shipment_context(self,shipment_id):
        s=self.one('SELECT * FROM shipments WHERE shipment_id=?',(shipment_id,))
        if not s: raise LookupError(shipment_id)
        a=self.one('SELECT * FROM accounts WHERE account_id=?',(s['account_id'],))
        p=self.one('SELECT * FROM products WHERE product_id=?',(s['product_id'],))
        l=self.one('SELECT * FROM inventory_lots WHERE lot_id=?',(s['lot_id'],))
        t=self.one('SELECT * FROM temperature_logs WHERE sensor_log_id=?',(s['sensor_log_id'],))
        parent=self.one('SELECT * FROM accounts WHERE account_id=?',(a['parent_account_id'],)) if a['parent_account_id'] else None
        contract=a['contract_ref']
        if contract=='INHERIT_PARENT': contract=parent['contract_ref'] if parent else None
        if contract=='INHERIT_PARENT': contract=None # only direct parent inheritance established in supplied policy
        return dict(shipment=s,account=a,product=p,lot=l,temperature=t,parent_account=parent,effective_commercial_contract=contract,facility_licence={k:a[k] for k in ('regulatory_licence_id','licence_status','licence_expiry','verified_ship_to_address')},cumulative_excursion_hours=round(t['prior_lot_excursion_hours']+t['current_leg_excursion_hours'],6),snapshot_date=self.one("SELECT value FROM snapshot_meta WHERE key='as_of'")['value'])
    def inventory(self,product_id,hub):
        # Return raw quantities and statuses, not dispatch eligibility.
        return [dict(x) for x in self.c.execute('SELECT * FROM inventory_lots WHERE product_id=? AND hub=? ORDER BY lot_id',(product_id,hub))]
    def active_staff(self,role,hub=None):
        return [dict(x) for x in self.c.execute('SELECT * FROM staff_authority WHERE role=? AND availability_status=\'ACTIVE\' AND (? IS NULL OR primary_hub=?) ORDER BY staff_id',(role,hub,hub))]
    def search(self,query='',*,jurisdiction=None,contract_ref=None,product_id=None,product_class=None,lot_id=None,document_ids=None,limit=8,include_reference=False):
        """Lexical evidence search or explicit document lookup. No historical policy retrieval."""
        if not 1<=limit<=100: raise ValueError('limit must be 1..100')
        words=re.findall(r'[\w]+',query,flags=re.UNICODE)[:40]
        if query.strip() and not words: return []
        if product_id:
            product=self.one('SELECT product_class FROM products WHERE product_id=?',(product_id,))
            if not product: raise LookupError(product_id)
            if product_class and product_class!=product['product_class']: raise ValueError('inconsistent product scope')
            product_class=product['product_class']
        # Restricted sections are excluded when context is unknown. Explicit doc lookup is for mandatory policy collection.
        sql="""SELECT c.*,d.document_id,d.filename,d.version,d.effective_date,d.status,d.sha256 FROM chunks c JOIN documents d ON c.doc_key=d.doc_key """
        args=[]; conditions=["d.status IN ('active','reference')" if include_reference else "d.status='active'", "d.effective_date <= (SELECT value FROM snapshot_meta WHERE key='as_of')"]
        for field,value in [('jurisdiction',jurisdiction),('contract_ref',contract_ref),('product_id',product_id),('product_class',product_class),('lot_id',lot_id)]:
            conditions.append(f'(c.{field} IS NULL OR c.{field}=?)'); args.append(value)
        if document_ids is not None:
            if not document_ids: return []
            conditions.append('d.document_id IN ('+','.join('?' for _ in document_ids)+')'); args.extend(document_ids)
        if words:
            sql+='JOIN chunk_fts ON chunk_fts.rowid=c.chunk_id '
            conditions.append('chunk_fts MATCH ?'); args.append(' OR '.join('"'+w+'"' for w in words))
        sql+=' WHERE '+' AND '.join(conditions)+(' ORDER BY bm25(chunk_fts),c.chunk_id' if words else ' ORDER BY d.document_id,c.start_line')+' LIMIT ?'; args.append(limit)
        return [dict(x) for x in self.c.execute(sql,args)]
