"""Natural language query plans compiled into allowlisted read-only PostgreSQL."""
from typing import Annotated, Literal
from datetime import date
from decimal import Decimal, InvalidOperation
import json
from pydantic import BaseModel, ConfigDict, Field
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
import db

# All identifiers and SQL expressions below are developer-controlled.
DATASETS = {
    "offers": (
        """SELECT o.offer_id, s.name AS supplier, p.name AS product, o.unit_price,
        o.currency, o.created_at, date_trunc('month',o.created_at)::date AS month
        FROM public.supplier_offers o
        JOIN public.suppliers s ON (s.user_id,s.supplier_id)=(o.user_id,o.supplier_id)
        JOIN public.products p ON (p.user_id,p.product_id)=(o.user_id,o.product_id)
        WHERE o.user_id=%s""",
        {"offer_id":"int","supplier":"text","product":"text","unit_price":"money",
         "currency":"text","created_at":"date","month":"date"},
    ),
    "purchases": (
        """SELECT r.request_id, r.offer_id, s.name AS supplier, p.name AS product,
        r.quantity, r.unit_price, r.total, r.currency, r.status, r.created_at,
        date_trunc('month',r.created_at)::date AS month
        FROM public.purchase_requests r
        JOIN public.supplier_offers o ON (r.user_id,r.offer_id)=(o.user_id,o.offer_id)
        JOIN public.suppliers s ON (s.user_id,s.supplier_id)=(o.user_id,o.supplier_id)
        JOIN public.products p ON (p.user_id,p.product_id)=(o.user_id,o.product_id)
        WHERE r.user_id=%s AND r.status='approved_internal'""",
        {"request_id":"int","offer_id":"int","supplier":"text","product":"text",
         "quantity":"int","unit_price":"money","total":"money","currency":"text",
         "status":"text","created_at":"date","month":"date"},
    ),
    "suppliers": (
        "SELECT supplier_id, name AS supplier FROM public.suppliers WHERE user_id=%s",
        {"supplier_id":"int","supplier":"text"},
    ),
    "products": (
        "SELECT product_id, name AS product FROM public.products WHERE user_id=%s",
        {"product_id":"int","product":"text"},
    ),
}

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Filter(StrictModel):
    column: str
    op: Literal["eq","contains","gt","gte","lt","lte","ne"] = "eq"
    value: str | int | float

class Metric(StrictModel):
    function: Literal["count","count_distinct","sum","avg","min","max"]
    column: str = "*"

class QueryPlan(StrictModel):
    dataset: Literal["offers","purchases","suppliers","products"]
    columns: list[str] = Field(default_factory=list, max_length=12,
                               description="Detail rows only: allowed column names.")
    filters: list[Filter] = Field(default_factory=list,max_length=10)
    group_by: list[str] = Field(default_factory=list,max_length=4)
    metrics: list[Metric] = Field(default_factory=list,max_length=5)
    sort_by: str | None = Field(default=None,description="Selected column or metric alias e.g. sum_total, count_rows")
    descending: bool = False
    limit: int = Field(default=25,ge=1,le=50)

def compile_query(plan: QueryPlan, user_id: str):
    if not isinstance(plan,QueryPlan):
        plan=QueryPlan.model_validate(plan)
    source, fields = DATASETS[plan.dataset]
    def col(name):
        if name not in fields:
            raise ValueError(f"Unknown column {name!r} for {plan.dataset}.")
        return name
    def unique(names):
        return list(dict.fromkeys(col(name) for name in names))
    columns=unique(plan.columns)
    groups=unique(plan.group_by)
    currencies = {"EGP","USD","EUR","SAR","AED","GBP"}
    explicit_currency = any(f.column=="currency" and f.op=="eq" and
                            str(f.value).upper() in currencies for f in plan.filters)
    params=[user_id]
    clauses=[]
    for f in plan.filters:
        name=col(f.column)
        kind=fields[name]
        if kind=="money" and not explicit_currency:
            raise ValueError("Specify a single currency for monetary thresholds.")
        value=f.value
        expr=name
        if kind=="money" or kind=="int":
            try:
                value=Decimal(str(value))
                if not value.is_finite() or abs(value)>Decimal("1e20"):
                    raise ValueError("Numeric filter out of range.")
                if kind=="int":
                    if value!=value.to_integral_value(): raise ValueError("Expected integer filter.")
                    value=int(value)
            except InvalidOperation as exc:
                raise ValueError("Invalid numeric filter.") from exc
        elif kind=="date":
            try: value=date.fromisoformat(str(value))
            except ValueError as exc: raise ValueError("Use YYYY-MM-DD for date filters.") from exc
            expr=f"{name}::date"
        else:
            value=str(value).strip()
            if not value or len(value)>240: raise ValueError("Invalid text filter.")
            if name=="currency":
                value=value.upper()
                if value not in currencies: raise ValueError("Unsupported currency.")
        if f.op=="contains":
            if kind!="text": raise ValueError("contains requires a text field.")
            clauses.append(f"strpos(lower({expr}), lower(%s)) > 0")
        elif kind=="text":
            if f.op not in ("eq","ne"): raise ValueError("Text filters use eq, ne or contains.")
            clauses.append(f"lower({expr}) {'=' if f.op=='eq' else '<>'} lower(%s)")
        else:
            op={"eq":"=","ne":"<>","gt":">","gte":">=","lt":"<","lte":"<="}[f.op]
            clauses.append(f"{expr} {op} %s")
        params.append(value)
    monetary_aliases=set()
    metric_sql=[]
    aliases=[]
    uses_money=False
    if plan.metrics or groups:
        if columns: raise ValueError("Use group_by and metrics, not detail columns, for aggregates.")
        for m in plan.metrics:
            fn=m.function
            name=m.column
            if name=="*":
                if fn!="count": raise ValueError("Only count supports '*'.")
                alias="count_rows"
                expr="COUNT(*)"
            else:
                name=col(name)
                if fn in ("sum","avg","min","max") and fields[name] not in ("money","int"):
                    raise ValueError("Numeric aggregate requires a numeric column.")
                alias=f"{fn}_{name}"
                expr=f"COUNT(DISTINCT {name})" if fn=="count_distinct" else f"{fn.upper()}({name})"
                if fields[name]=="money":
                    uses_money=True
                    if fn not in ("count","count_distinct"): monetary_aliases.add(alias)
            if alias not in aliases:
                aliases.append(alias)
                metric_sql.append(f"{expr} AS {alias}")
        if any(fields[g]=="money" for g in groups): uses_money=True
        if uses_money and "currency" not in groups: groups.append("currency")
        selected=groups+aliases
        select=groups+metric_sql
    else:
        columns=columns or list(fields)
        if any(fields[c]=="money" for c in columns) and "currency" not in columns:
            columns.append("currency")
        selected=columns
        select=columns
    if not selected: raise ValueError("Select columns or metrics.")
    order=plan.sort_by
    if order is not None:
        if order not in selected: raise ValueError("Sort field must be selected.")
        if (order in monetary_aliases or fields.get(order)=="money") and not explicit_currency:
            raise ValueError("Specify one currency before ranking by price or purchase value.")
    sql=f"WITH records AS ({source})\nSELECT {', '.join(select)}\nFROM records"
    if clauses: sql+="\nWHERE "+" AND ".join(clauses)
    if groups: sql+="\nGROUP BY "+", ".join(groups)
    if order:
        sql+=f"\nORDER BY {order} {'DESC' if plan.descending else 'ASC'} NULLS LAST"
    elif groups:
        sql+="\nORDER BY "+", ".join(groups)
    elif not plan.metrics:
        sql+="\nORDER BY "+next(iter(fields))
    sql+="\nLIMIT %s"
    params.append(plan.limit+1)
    return sql,tuple(params)

def execute_plan(plan,user_id):
    if not isinstance(plan,QueryPlan):
        plan=QueryPlan.model_validate(plan)
    sql,params=compile_query(plan,user_id)
    with db.connection() as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute("SET LOCAL statement_timeout = '5000ms'")
        rows=conn.execute(sql,params).fetchall()
    return {"status":"ok","sql":sql,"parameters":["<current user>"]+list(params[1:]),
            "rows":rows[:plan.limit],"more_rows":len(rows)>plan.limit,"limit":plan.limit}

@tool
def query_database(plan: QueryPlan, user_id: Annotated[str, InjectedState("user_id")]) -> str:
    """Run a safe SQL analytics query on this user's saved local database.
    Dataset offers: offer_id,supplier,product,unit_price,currency,created_at,month.
    Dataset purchases: request_id,offer_id,supplier,product,quantity,unit_price,total,currency,status,created_at,month.
    Dataset suppliers: supplier_id,supplier. Dataset products: product_id,product.
    Filters eq,ne,contains,gt,gte,lt,lte; dates YYYY-MM-DD. Aggregate via metrics
    (count with '*', count_distinct, sum, avg, min, max) and group_by.
    Metric aliases count_rows, sum_total, avg_unit_price etc.
    Never mix currencies; monetary ranking/thresholds need currency eq filter.
    Use this for counts, aggregate spend, date filters and saved-record comparisons.
    No arbitrary SQL or write access. Returns actual rows plus compiled SQL."""
    try:
        return json.dumps(execute_plan(plan,user_id),ensure_ascii=False,default=str)
    except (ValueError,db.DatabaseUnavailable) as exc:
        return json.dumps({"status":"error","message":str(exc)},ensure_ascii=False)
