"""Review and atomically import user-provided quotes into existing tables."""
from io import BytesIO, StringIO
from zipfile import ZipFile
from hashlib import sha256
import csv
import json
import db
from validation import validate, money

HEADERS=["supplier","product","unit_price","currency","source","notes"]
REQUIRED=set(HEADERS[:4])
MAX_ROWS=200
MAX_BYTES=2_000_000

def parse_quotes(filename, data):
    if not data or len(data)>MAX_BYTES: raise ValueError("File must be between 1 byte and 2 MB.")
    if filename.lower().endswith(".csv"):
        reader=csv.reader(StringIO(data.decode("utf-8-sig")))
        header=next(reader,[])
        body=reader
        return _parse(header,body)
    if filename.lower().endswith(".xlsx"):
        from openpyxl import load_workbook
        with ZipFile(BytesIO(data)) as archive:
            if sum(f.file_size for f in archive.infolist())>20_000_000:
                raise ValueError("Workbook is too large when decompressed.")
        book=load_workbook(BytesIO(data),read_only=True,data_only=False,keep_links=False)
        try:
            sheet=book.active
            def rows():
                for row in sheet.iter_rows(max_col=7):
                    if any(c.data_type=="f" for c in row):
                        raise ValueError("Formula cells are not accepted; provide values.")
                    vals=[c.value for c in row]
                    while vals and vals[-1] is None: vals.pop()
                    yield vals
            body=rows()
            return _parse(next(body,[]),body)
        finally: book.close()
    raise ValueError("Upload CSV or XLSX only.")

def _parse(header,body):
    header=[str(x or "").strip().lower() for x in header]
    if len(set(header))!=len(header) or not REQUIRED.issubset(header) or set(header)-set(HEADERS):
        raise ValueError("Use the template headings: "+", ".join(HEADERS))
    result=[]
    for line,raw in enumerate(body,start=2):
        if line>MAX_ROWS+1: raise ValueError("Maximum 200 data rows per import.")
        if not any(v not in (None,"") for v in raw): continue
        if len(raw)>len(header): raise ValueError(f"Unexpected extra cells on row {line}.")
        d=dict(zip(header,raw))
        d={k:(str(v).strip() if v is not None else "") for k,v in d.items()}
        d["source"]=d.get("source") or "User-provided quote (import)"
        d["notes"]=d.get("notes") or "Tax, shipping and other terms not verified."
        try: result.append(validate("propose_offer",d))
        except ValueError as exc: raise ValueError(f"Row {line}: {exc}") from exc
    if not result: raise ValueError("No data rows found.")
    return result

def import_approved(user_id,rows):
    if not 1<=len(rows)<=MAX_ROWS: raise ValueError("Invalid import size.")
    rows=[validate("propose_offer",r) for r in rows]
    fingerprint=sha256(json.dumps([user_id,rows],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    saved=skipped=0
    with db.connection() as conn:
        conn.execute("INSERT INTO public.users(user_id) VALUES (%s) ON CONFLICT DO NOTHING",(user_id,))
        for i,r in enumerate(rows):
            event=sha256(f"bulk-offer:{fingerprint}:{i}".encode()).hexdigest()
            created=conn.execute("""INSERT INTO public.approvals(event_id,user_id,action,outcome,summary)
                VALUES (%s,%s,'propose_offer','approved','Import processing')
                ON CONFLICT(event_id) DO NOTHING RETURNING event_id""",(event,user_id)).fetchone()
            if not created:
                skipped+=1
                continue
            ids=[]
            for table,idcol,name in (("suppliers","supplier_id",r["supplier"]),("products","product_id",r["product"])):
                item=conn.execute(f"""INSERT INTO public.{table}(user_id,name,name_key) VALUES (%s,%s,%s)
                    ON CONFLICT(user_id,name_key) DO UPDATE SET name=EXCLUDED.name RETURNING {idcol}""",
                    (user_id,name,name.casefold())).fetchone()
                ids.append(item[idcol])
            row=conn.execute("""INSERT INTO public.supplier_offers
                (user_id,supplier_id,product_id,unit_price,currency,source,notes)
                VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING offer_id""",
                (user_id,*ids,money(r["unit_price"]),r["currency"],r["source"],r["notes"])).fetchone()
            conn.execute("UPDATE public.approvals SET summary=%s WHERE event_id=%s",
                         (f"Imported offer #{row['offer_id']} from reviewed file.",event))
            saved+=1
    return saved,skipped
