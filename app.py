"""ProcureDesk: a local AI chat and read-only procurement dashboard."""
from uuid import uuid4
from decimal import Decimal
import os
import time
import pandas as pd
import streamlit as st
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command
from config import model_name, get_llm
from graph import get_graph
from util import extract_text
import db
import dashboard
from portfolio_pages import show_analytics, show_import, show_ranking, render_sql_history
# ProcureDesk portfolio update v1

st.set_page_config(page_title="ProcureDesk | Procurement workspace", page_icon="📦", layout="wide")
st.markdown("""
<style>
[data-testid="stAppViewContainer"], [data-testid="stHeader"] {background:#f4f7fb}
[data-testid="stSidebar"] {background:#e9eff6; border-right:1px solid #d5e0eb}
[data-testid="stMainBlockContainer"] {max-width:1280px; padding-top:3rem; padding-bottom:3rem}
[data-testid="stMetric"] {background:#fff; padding:1rem 1.15rem; border:1px solid #dae4ef;
 border-radius:14px; min-height:105px}
[data-testid="stChatMessage"] {background:#fff; border:1px solid #dae4ef;
 border-radius:14px; padding:16px; margin-bottom:8px}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:14px}
[data-testid="stSidebar"] [data-testid="stRadio"] label {padding:5px 0}
h1,h2,h3 {letter-spacing:-.025em}
</style>
""", unsafe_allow_html=True)

user_id = os.getenv("PROCUREMENT_USER","mai")
graph = get_graph()

def new_chat():
    st.session_state.thread_id = str(uuid4())
    st.session_state.pop("run_error",None)
    st.session_state.pop("last_duration",None)
    st.session_state.view = "AI assistant"

def check_database():
    try:
        db.initialize()
        db.ensure_user(user_id)
        st.session_state.database_enabled=True
        st.session_state.db_error=""
    except (db.DatabaseUnavailable,ValueError) as exc:
        st.session_state.database_enabled=False
        st.session_state.db_error=str(exc)

if "thread_id" not in st.session_state:
    new_chat()
if "database_enabled" not in st.session_state:
    check_database()

with st.sidebar:
    st.markdown("## 📦 ProcureDesk")
    st.caption("Procurement workspace")
    st.button("＋ New conversation", type="primary", use_container_width=True, on_click=new_chat)
    page = st.radio("Workspace",["AI assistant","Overview","Supplier offers","Purchase requests","Analytics","Import quotes","Supplier ranking","Activity"], key="view")
    st.divider()
    st.caption("AI model")
    st.write(model_name())
    st.caption("MemorySaver · current conversation")
    st.divider()
    st.caption("Local PostgreSQL")
    if st.session_state.database_enabled:
        st.success("Connected")
    else:
        st.warning("Chat-only mode")
        with st.expander("Connection details"):
            st.write(st.session_state.db_error)
            st.caption("If .env changed, restart Streamlit.")
    if st.button("Refresh connection", use_container_width=True):
        check_database()
        st.rerun()
    if "last_duration" in st.session_state:
        st.caption(f"Last response: {st.session_state.last_duration:.1f} s")

def money_text(amount):
    return f"{Decimal(str(amount)):,.2f}"

def show_table(rows, fields, empty, money_fields=()):
    if not rows:
        st.info(empty)
        return
    records=[]
    for row in rows:
        item={}
        for key,label in fields:
            value=row.get(key,"")
            if key in money_fields and value is not None:
                value=money_text(value)
            elif key=="status" and value=="approved_internal":
                value="Internally approved"
            item[label]=value
        records.append(item)
    st.dataframe(pd.DataFrame(records),hide_index=True,use_container_width=True)

OFFER_FIELDS=[("offer_id","ID"),("supplier","Supplier"),("product","Product"),
              ("unit_price","Unit price"),("currency","Currency"),("source","Source"),
              ("notes","Terms / notes"),("created_at","Saved")]
REQUEST_FIELDS=[("request_id","Request ID"),("offer_id","Offer ID"),("supplier","Supplier"),
                ("product","Product"),("quantity","Quantity"),("unit_price","Unit price"),
                ("total","Total"),("currency","Currency"),("status","Status"),("created_at","Saved")]

def dashboard_available():
    if not st.session_state.database_enabled:
        st.warning("Connect local PostgreSQL to view saved business data. AI chat remains available.")
        return False
    return True

def overview():
    st.title("Procurement overview")
    st.caption("Live business records from your local PostgreSQL database.")
    if not dashboard_available():
        return
    counts, totals=dashboard.summary(user_id)
    for col, label, key in zip(st.columns(4),["Suppliers","Products","Saved offers","Purchase requests"],
                               ["suppliers","products","offers","requests"]):
        col.metric(label,int(counts[key]))
    st.markdown("### Approved purchase value")
    if totals:
        cols=st.columns(min(3,len(totals)))
        for i,row in enumerate(totals):
            cols[i%len(cols)].metric(row["currency"],money_text(row["total"]),
                                    help=f"{row['requests']} internally approved requests")
        st.caption("Totals remain separate by currency; no currency conversion is assumed.")
    else:
        st.info("No internally approved purchase requests yet.")
    st.markdown("### Recently saved offers")
    show_table(db.offers(user_id)[:5],OFFER_FIELDS[:5],"Ask the assistant to save a supplier quote.",("unit_price",))
    st.markdown("### Recent purchase requests")
    show_table(db.purchases(user_id)[:5],REQUEST_FIELDS,"No requests have been approved.",("unit_price","total"))

def supplier_offers():
    st.title("Supplier offers")
    st.caption("Saved quotations and price comparison. Up to 100 recent matching offers.")
    if not dashboard_available():
        return
    search=st.text_input("Search products or suppliers",placeholder="e.g. laptop or office chair")
    rows=db.offers(user_id,search.strip())
    show_table(rows,OFFER_FIELDS,"No matching saved offers.",("unit_price",))
    if not rows:
        return
    st.markdown("### Compare quotations")
    products=sorted({r["product"] for r in rows},key=str.casefold)
    left,right=st.columns(2)
    product=left.selectbox("Product",products)
    currencies=sorted({r["currency"] for r in rows if r["product"]==product})
    currency=right.selectbox("Currency",currencies)
    selected=[r for r in rows if r["product"]==product and r["currency"]==currency]
    if not selected:
        return
    selected.sort(key=lambda r: Decimal(str(r["unit_price"])))
    lowest=selected[0]
    with st.container(border=True):
        st.caption("Lowest saved unit price")
        st.metric(lowest["supplier"],f"{money_text(lowest['unit_price'])} {currency}")
        st.caption("Price only. Compare warranty, tax, delivery, specifications and other terms before approval.")
    data=pd.DataFrame([{"Supplier / offer":f"{r['supplier']} · #{r['offer_id']}",
                        f"Unit price ({currency})":float(r["unit_price"])} for r in selected])
    st.bar_chart(data,x="Supplier / offer",y=f"Unit price ({currency})",horizontal=True)
    show_table(selected,OFFER_FIELDS[:7],"No quotations.",("unit_price",))

def purchase_requests():
    st.title("Purchase requests")
    st.caption("Internal records only. No external orders or payments are sent.")
    if not dashboard_available():
        return
    _,totals=dashboard.summary(user_id)
    if totals:
        cols=st.columns(min(3,len(totals)))
        for i,row in enumerate(totals):
            cols[i%len(cols)].metric(f"Total · {row['currency']}",money_text(row["total"]))
    rows=db.purchases(user_id)
    st.markdown("### Saved requests")
    st.caption("Latest 100 records")
    show_table(rows,REQUEST_FIELDS,"No approved purchase requests.",("unit_price","total"))

def activity():
    st.title("Activity & preferences")
    st.caption("Review human decisions and long-term procurement preferences.")
    if not dashboard_available():
        return
    st.markdown("### Approval history")
    show_table(db.audit(user_id),[("action","Action"),("outcome","Decision"),("summary","Result"),
                                  ("created_at","Time")],"No decisions recorded.")
    st.markdown("### Remembered preferences")
    show_table(db.preferences(user_id),[("preference_key","Preference"),("preference_value","Value")],
               "No preferences saved.")

def chat():
    st.title("AI procurement assistant")
    st.caption("Research suppliers, compare quotations and prepare purchase requests.")
    try:
        get_llm()
    except Exception as exc:
        st.error(f"AI model unavailable ({type(exc).__name__}). Check the API key and model in .env.")
        return
    config={"configurable":{"thread_id":st.session_state.thread_id},"recursion_limit":20}
    snapshot=graph.get_state(config)
    messages=snapshot.values.get("messages",[])
    pending=[i for task in snapshot.tasks for i in task.interrupts]

    def run(payload):
        start=time.perf_counter()
        st.session_state.pop("run_error",None)
        try:
            with st.spinner("Working on your request…"):
                graph.invoke(payload,config=config)
        except Exception as exc:
            st.session_state.run_error=(
                f"Request failed ({type(exc).__name__}). Check model access, quota and network. "
                "Retry the unfinished request or start a new conversation."
            )
        st.session_state.last_duration=time.perf_counter()-start
        st.rerun()

    def ask(prompt):
        run({"messages":[("user",prompt)],"user_id":user_id,"search_results":[],
             "database_enabled":st.session_state.database_enabled})

    if not messages:
        with st.container(border=True):
            st.markdown("### What are you sourcing?")
            st.write("Start with a product, a budget or a supplier quote.")
            cols=st.columns(3)
            examples=[
                ("Compare my offers","Compare my saved supplier offers."),
                ("Research suppliers","Find office furniture suppliers in Egypt with source links."),
                ("Plan a purchase","What should I consider when buying 20 laptops for my company?")
            ]
            for col,(label,prompt) in zip(cols,examples):
                if col.button(label,use_container_width=True,key=f"prompt_{label}"):
                    ask(prompt)
    for msg in messages:
        if isinstance(msg,HumanMessage):
            with st.chat_message("user"):
                st.markdown(extract_text(msg.content))
        elif isinstance(msg,AIMessage) and not msg.tool_calls:
            value=extract_text(msg.content)
            if value:
                with st.chat_message("assistant"):
                    st.markdown(value)
    render_sql_history(messages)
    research=[m for m in messages if isinstance(m,ToolMessage) and m.name in ("search_web","scrape_page")]
    if research:
        with st.expander("Research sources"):
            for msg in research[-6:]:
                st.caption(msg.name)
                st.code(extract_text(msg.content),language="text")
    if st.session_state.get("run_error"):
        st.error(st.session_state.run_error)
    if pending:
        payload=pending[0].value
        with st.container(border=True):
            st.warning("Review this proposed database action before saving.")
            for key,value in payload["details"].items():
                # Values are displayed as plain text, not interpreted as HTML.
                st.write(f"**{key.replace('_',' ').title()}:**")
                st.text(str(value))
            left,right=st.columns(2)
            if left.button("Approve",type="primary",use_container_width=True):
                run(Command(resume={"approved":True}))
            if right.button("Reject",use_container_width=True):
                run(Command(resume={"approved":False}))
    elif snapshot.next:
        st.warning("An unfinished request is waiting.")
        if st.button("Retry request"):
            run(None)
    else:
        prompt=st.chat_input("Ask about products, suppliers or purchase requests…")
        if prompt:
            ask(prompt)

views={"AI assistant":chat,"Overview":overview,"Supplier offers":supplier_offers,
       "Purchase requests":purchase_requests,"Activity":activity,
       "Analytics":lambda:show_analytics(user_id),"Import quotes":lambda:show_import(user_id),
       "Supplier ranking":lambda:show_ranking(user_id)}
try:
    views[page]()
except db.DatabaseUnavailable as exc:
    st.session_state.database_enabled=False
    st.session_state.db_error=str(exc)
    st.error("PostgreSQL became unavailable. Refresh the connection to view business data.")
