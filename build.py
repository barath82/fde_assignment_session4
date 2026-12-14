"""Build a fresh, read-only-for-consumers snapshot. Python standard library only."""
import argparse, csv, hashlib, json, re, sqlite3
from decimal import Decimal
from pathlib import Path
HERE = Path(__file__).resolve().parent
AS_OF = '2026-12-01'
# Reviewed against document headers; not guessed from filenames.
META = [
 ('SOP-01*SUPERSEDED*','SOP-01','2.4','2024-03-15','superseded'),
 ('SOP-01*CURRENT*','SOP-01','3.2','2026-09-01','active'),
 ('SOP-02*','SOP-02','2.1','2026-08-15','active'),
 ('SOP-03*','SOP-03','4.0','2026-10-01','active'),
 ('SOP-04*','SOP-04','2.5','2026-06-01','active'),
 ('SOP-05*','SOP-05','3.0','2026-07-01','active'),
 ('SOP-06*','SOP-06','1.8','2026-09-15','active'),
 ('SOP-07*','SOP-07','2.0','2026-05-01','active'),
 ('PRODUCT_STABILITY*','PRODUCT_STABILITY_HANDBOOK',None,'2026-09-01','active'),
 ('CUSTOMER_CONTRACT*','CUSTOMER_CONTRACT_SPECIAL_CLAUSES',None,'2026-11-10','active'),
 ('MEMO-2026-06*','MEMO-2026-06',None,'2026-06-12','rejected'),
 ('MEMO-2026-08*','MEMO-2026-08',None,'2026-11-27','active'),
 ('MEMO-2026-10*','MEMO-2026-10',None,'2026-10-18','reference'),
 ('MEMO-2026-11*','MEMO-2026-11',None,'2026-11-29','active')]
MONEY={'unit_price_usd':'unit_price_cents','order_value_usd':'order_value_cents','max_credit_approval_usd':'max_credit_approval_cents'}
BOOL={'is_controlled','subrogation_open','can_approve_qa_release','can_approve_controlled_override'}

def insert(c,table,row):
    cols=','.join(row); qs=','.join('?' for _ in row)
    c.execute(f'INSERT INTO {table} ({cols}) VALUES ({qs})',tuple(row.values()))

def clean(row):
    out={}
    for k,v in row.items():
        if k in MONEY:
            n=Decimal(v)*100
            if n!=n.to_integral_value(): raise ValueError(f'Fractional cent: {v}')
            out[MONEY[k]]=int(n)
        elif k in BOOL:
            out[k]={'true':1,'false':0}[v.lower()]
        else: out[k]=v if v!='' else None
    return out

def chunks(doc_id,text):
    lines=text.splitlines(); starts=[i for i,l in enumerate(lines) if l.startswith('## ')]
    for start,end in zip(starts,starts[1:]+[len(lines)]):
        heading=lines[start][3:]; body='\n'.join(lines[start:end]).strip()
        region=contract=product=cls=lot=None
        if doc_id=='SOP-06':
            region='EU' if 'European Union' in heading else 'IN' if 'India' in heading else None
        if doc_id=='MEMO-2026-08' and 'Freeze' in heading: lot='LOT-NB-4419'
        if doc_id=='CUSTOMER_CONTRACT_SPECIAL_CLAUSES' and 'Key Strategic' in heading:
            for i in range(start+1,end):
                m=re.search(r'`(MSA-[A-Z0-9-]+)`',lines[i])
                if m: yield (heading,i+1,i+1,None,m.group(1),None,None,None,lines[i])
            continue
        if doc_id=='PRODUCT_STABILITY_HANDBOOK' and 'Ceilings' in heading:
            for i in range(start+1,end):
                m=re.match(r'\| \*\*([^*]+)\*\*',lines[i])
                if m: yield (heading,i+1,i+1,None,None,None,m.group(1),None,lines[i])
                elif lines[i].startswith('*Note:'): yield (heading,i+1,i+1,None,None,None,None,None,lines[i])
            continue
        yield (heading,start+1,end,region,contract,product,cls,lot,body)

def build(data,db):
    data=Path(data); db=Path(db); tmp=db.with_suffix(db.suffix+'.tmp')
    if tmp.exists(): tmp.unlink()
    ex=data/'structured_exports'; c=sqlite3.connect(tmp)
    try:
        c.executescript((HERE/'schema.sql').read_text()); c.execute('BEGIN')
        for name in ['accounts','products','inventory_lots','shipments','staff_authority']:
            with (ex/f'{name}.csv').open(newline='',encoding='utf-8-sig') as f:
                for row in csv.DictReader(f): insert(c,name,clean(row))
        for row in json.loads((ex/'temperature_logs.json').read_text()):
            insert(c,'temperature_logs',{k:json.dumps(v) if isinstance(v,list) else v for k,v in row.items()})
        reg=json.loads((ex/'regulatory_rules.json').read_text()); assert reg['reference_date']==AS_OF
        for key,row in reg['jurisdictions'].items(): insert(c,'regulatory_rules',{'jurisdiction':key,**row})
        insert(c,'snapshot_meta',{'key':'as_of','value':AS_OF})
        policy=data/'policies_and_sops'; seen=set()
        for pattern,doc_id,version,effective,status in META:
            paths=list(policy.glob(pattern)); assert len(paths)==1,(pattern,paths)
            p=paths[0]; seen.add(p); raw=p.read_bytes(); text=raw.decode('utf-8'); key=p.stem
            insert(c,'documents',dict(doc_key=key,document_id=doc_id,filename=p.name,version=version,effective_date=effective,status=status,sha256=hashlib.sha256(raw).hexdigest(),original_text=text))
            for part in chunks(doc_id,text):
                fields='heading start_line end_line jurisdiction contract_ref product_id product_class lot_id body'.split()
                insert(c,'chunks',{'doc_key':key,**dict(zip(fields,part))})
        assert seen==set(policy.glob('*.md')), 'Unreviewed policy document: update metadata first'
        c.execute("INSERT INTO chunk_fts(chunk_fts) VALUES ('rebuild')")
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
        mismatch=c.execute('''SELECT s.shipment_id FROM shipments s JOIN temperature_logs t ON t.sensor_log_id=s.sensor_log_id WHERE t.shipment_id!=s.shipment_id OR t.lot_id!=s.lot_id OR t.product_id!=s.product_id''').fetchall()
        assert not mismatch,mismatch
        c.commit()
        counts={t:c.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ['accounts','products','inventory_lots','shipments','temperature_logs','staff_authority','regulatory_rules','documents','chunks']}
    except Exception:
        c.close(); tmp.unlink(missing_ok=True); raise
    c.close(); tmp.replace(db); return counts

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--data',type=Path,required=True); p.add_argument('--db',type=Path,default=HERE/'northstar.db'); a=p.parse_args(); print(json.dumps(build(a.data,a.db),indent=2))
