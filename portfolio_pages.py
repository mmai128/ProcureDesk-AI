"""Additional Streamlit workspace pages; no change to the existing agent's approval flow."""
import json
from io import BytesIO
import pandas as pd
import streamlit as st
import db
from sql_analytics import execute_plan
from bulk_import import parse_quotes, import_approved
from supplier_ranking import rank_offers

def _data(user_id,**plan):
    result=execute_plan(plan,user_id)
    if result["more_rows"]:
        st.caption(f"Showing the first {result['limit']} groups.")
    return pd.DataFrame(result["rows"])

def show_analytics(user_id):
    st.title("Procurement analytics")
    st.caption("Approved internal requests from your local database. Currency totals are never combined.")
    if not st.session_state.get("database_enabled"):
        st.warning("Connect PostgreSQL first.")
        return
    totals=_data(user_id,dataset="purchases",group_by=["currency"],
                 metrics=[{"function":"sum","column":"total"},{"function":"count","column":"*"}])
    if totals.empty:
        st.info("No purchase requests yet.")
        return
    for col,row in zip(st.columns(len(totals)),totals.to_dict("records")):
        col.metric(f"{row['currency']} · approved value",f"{row['sum_total']:,.2f}",
                   help=f"{row['count_rows']} requests")
    currency=st.selectbox("Analyze currency",totals["currency"].tolist(),key="analytics_currency")
    filters=[{"column":"currency","value":currency}]
    st.subheader("Monthly purchase value")
    monthly=_data(user_id,dataset="purchases",group_by=["month"],metrics=[{"function":"sum","column":"total"}],
                  filters=filters,sort_by="month",descending=True,limit=50)
    if not monthly.empty:
        monthly=monthly.sort_values("month")
        monthly["sum_total"]=monthly["sum_total"].astype(float)
        st.line_chart(monthly,x="month",y="sum_total")
    st.subheader(f"Purchase value by supplier · {currency}")
    suppliers=_data(user_id,dataset="purchases",group_by=["supplier"],metrics=[{"function":"sum","column":"total"}],
                    filters=filters,sort_by="sum_total",descending=True,limit=20)
    if not suppliers.empty:
        suppliers["sum_total"]=suppliers["sum_total"].astype(float)
        st.bar_chart(suppliers,x="supplier",y="sum_total",horizontal=True)
        st.dataframe(suppliers,hide_index=True,use_container_width=True)
    st.subheader("Most requested products by quantity")
    products=_data(user_id,dataset="purchases",group_by=["product"],metrics=[{"function":"sum","column":"quantity"}],
                   sort_by="sum_quantity",descending=True,limit=20)
    st.dataframe(products,hide_index=True,use_container_width=True)

def show_import(user_id):
    st.title("Import supplier quotes")
    st.caption("Review validated quotations before saving. Upload up to 200 rows per CSV or Excel file.")
    st.download_button("Download CSV template",
        "supplier,product,unit_price,currency,source,notes\nExample Supplier,office chair,2500,EGP,User-provided quote,Demo row - replace before import\n",
        file_name="quotes_template.csv",mime="text/csv")
    if not st.session_state.get("database_enabled"):
        st.warning("Connect PostgreSQL first.")
        return
    file=st.file_uploader("Quotation file",type=["csv","xlsx"])
    if file is None: return
    try:
        rows=parse_quotes(file.name,file.getvalue())
    except Exception as exc:
        st.error(f"File not accepted: {exc}" if isinstance(exc,(ValueError,UnicodeError)) else
                 f"Unable to read file ({type(exc).__name__}). Check the template and Excel support.")
        return
    st.success(f"{len(rows)} validated rows — nothing saved yet.")
    st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
    with st.form("approve_import"):
        confirm=st.checkbox("I reviewed these quotations and approve saving them to PostgreSQL.")
        submitted=st.form_submit_button("Approve and import",type="primary")
    if submitted:
        if not confirm:
            st.warning("Review and confirm before saving.")
            return
        saved,skipped=import_approved(user_id,rows)
        st.success(f"Saved {saved} offers. Skipped {skipped} already-imported rows from the identical batch.")

def show_ranking(user_id):
    st.title("Supplier decision matrix")
    st.caption("Compare saved quotes for a single product and currency using evidence you enter. No invented ratings.")
    if not st.session_state.get("database_enabled"):
        st.warning("Connect PostgreSQL first.")
        return
    offers=db.offers(user_id)
    if not offers:
        st.info("Save or import a few quotations first.")
        return
    product=st.selectbox("Product",sorted({r["product"] for r in offers}))
    currency=st.selectbox("Currency",sorted({r["currency"] for r in offers if r["product"]==product}))
    choices=[r for r in offers if r["product"]==product and r["currency"]==currency]
    ids=st.multiselect("Choose quotations (latest 100 saved offers)",
        [r["offer_id"] for r in choices],default=[r["offer_id"] for r in choices[:min(5,len(choices))]],
        format_func=lambda i:next(f"#{r['offer_id']} · {r['supplier']}" for r in choices if r["offer_id"]==i))
    chosen=[r for r in choices if r["offer_id"] in ids]
    if len(chosen)<2:
        st.info("Choose at least two quotations for a fair comparison.")
        return
    st.markdown("### Criteria weights")
    cols=st.columns(4)
    weights={k:col.number_input(label,min_value=0,max_value=100,value=default,step=5,key=f"rank_w_{k}")
             for col,(k,label,default) in zip(cols,[
                 ("price","Price",40),("quality","Quality",30),("warranty","Warranty",15),("delivery","Delivery",15)])}
    st.caption("Weights are normalized automatically. Set any criterion to zero if you do not have reliable evidence.")
    original=[{"offer_id":r["offer_id"],"supplier":r["supplier"],"price":float(r["unit_price"]),
               "quality":None,"warranty":None,"delivery":None} for r in chosen]
    frame=pd.DataFrame(original)
    for key in ("quality","warranty","delivery"):
        frame[key]=frame[key].astype("Float64")
    edited=st.data_editor(frame,hide_index=True,disabled=["offer_id","supplier","price"],
        column_config={"price":st.column_config.NumberColumn(f"Unit price ({currency})",format="%.2f"),
                       "quality":st.column_config.NumberColumn("Quality (1–5)",min_value=1,max_value=5,step=1),
                       "warranty":st.column_config.NumberColumn("Warranty (months)",min_value=0,step=1),
                       "delivery":st.column_config.NumberColumn("Delivery (days)",min_value=0,step=1)},
        key=f"rank_inputs_{product}_{currency}_{','.join(map(str,ids))}",use_container_width=True)
    if st.button("Calculate recommendation",type="primary"):
        details=[{**r,"currency":currency,"product":product} for r in edited.to_dict("records")]
        try: ranked=rank_offers(details,weights)
        except ValueError as exc:
            st.warning(str(exc))
            return
        st.metric("Highest weighted score",f"{ranked[0]['supplier']} · {ranked[0]['score']:.1f}/100")
        st.dataframe(pd.DataFrame(ranked)[["offer_id","supplier","price","quality","warranty","delivery","score"]],
                     hide_index=True,use_container_width=True)
        st.caption("Relative comparison: price and delivery lower is better; quality and warranty higher is better. Scores are not external ratings. Equal scores are ties. No order is placed.")

def render_sql_history(messages):
    from langchain_core.messages import ToolMessage
    found=[]
    for msg in messages:
        if isinstance(msg,ToolMessage) and msg.name=="query_database":
            try:
                data=json.loads(msg.content)
                if data.get("status")=="ok": found.append(data)
            except (ValueError,TypeError,AttributeError):
                continue
    if not found: return
    with st.expander("SQL query details · latest queries"):
        st.caption("Queries are compiled from validated plans; values are bound separately.")
        for item in found[-3:]:
            st.code(item["sql"],language="sql")
            st.write("Bound parameters:",item["parameters"])
            if item["rows"]: st.dataframe(pd.DataFrame(item["rows"]),hide_index=True,use_container_width=True)
            else: st.info("No matching records.")
            if item["more_rows"]: st.caption(f"Result limited to {item['limit']} rows.")
