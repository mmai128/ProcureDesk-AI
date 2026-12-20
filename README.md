# ProcureDesk AI — Database-Integrated Procurement Chatbot

An AI-powered procurement chatbot that connects a LangGraph agent to a local
PostgreSQL database. Research suppliers, store and compare quotations, prepare
internal purchase requests, and ask questions about saved records in natural language.

## Features

- Streamlit chat and procurement dashboard
- Fast LLM inference through Groq (GPT-OSS 20B in the demonstrated configuration)
- LangGraph tool calling, MemorySaver conversation context, and interrupt/resume
- Persistent business records in PostgreSQL through pg8000
- Natural-language-to-SQL analytics via validated query plans and parameterized, read-only SQL
- Supplier quotation import from CSV/XLSX with validation, explicit approval, and atomic saving
- Spend analytics by month, currency and supplier; top products by requested quantity
- Transparent weighted supplier ranking using actual prices and user-entered quality, warranty and delivery data
- Approval history; business-data writes require user review
- Chat-only fallback if local PostgreSQL is unavailable

## Architecture

```mermaid
flowchart TD
  U[User] --> UI[Streamlit chat and dashboard]
  UI --> A[LangGraph agent]
  A --> L[Groq LLM]
  A <--> M[MemorySaver]
  A --> W[Research tools]
  A --> Q[Validated SQL query plan]
  Q --> R[Parameterized read-only SQL]
  A --> H[Human approval]
  UI --> I[Validated file import and review]
  H --> D[(Local PostgreSQL)]
  I --> D
  R --> D
  D --> P[Analytics and supplier ranking]
  P --> UI
```

The chatbot does not execute arbitrary model-generated SQL. Its query planner
chooses allowlisted datasets, filters, numeric aggregates, groups and ordering;
the Python compiler constructs SQL, binds values and sets a read-only transaction
and statement timeout. Business queries are scoped to the configured local user.
Currency totals and monetary rankings do not mix currencies.

## Stack

Python 3.12 · LangChain · LangGraph · Groq · PostgreSQL · pg8000 · Streamlit · pandas · openpyxl

## Setup (Windows)

Use Python 3.12 and a local PostgreSQL server (e.g. PostgreSQL 17). Create the
`procurement` database and a database account with appropriate access in pgAdmin.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set the actual API key, model and local database credentials in `.env`.
See `config.py` and the example for the active provider's environment variables.
For a previously working installation, keep its existing environment and .env.

```powershell
python init_db.py
python -m streamlit run app.py
```

Open http://127.0.0.1:8501. CLI alternative: `python cli.py`.

## Try it

1. "Save a user-provided offer for office chairs at 2500 EGP from Demo Supplier."
2. Review the proposal and approve it.
3. "How many suppliers and offers are saved?"
4. "List the cheapest 5 office chair offers in EGP."
5. "Create an internal purchase request for 20 chairs using offer #1." Use the
   actual offer ID, review the total, then approve.
6. "Show total approved purchase value by supplier in EGP."
7. Open **SQL query details** beneath the AI response to inspect the compiled SQL.
8. Upload your own quotations under **Import quotes** and approve the preview.
9. Explore **Analytics** and choose comparable offers in **Supplier ranking**.
   Enter verified criteria (quality 1–5, warranty months, delivery days), or set
   unknown criteria weights to zero.

All example suppliers and prices are synthetic. The application never places
external orders or processes payments.

## Tests

```powershell
python -m unittest discover -s tests -v
python -m unittest test_portfolio_update -v
```

The tests cover query validation, user scoping, currency rules, parameter binding,
CSV/XLSX validation, approval behavior, and scoring. A live PostgreSQL server
and working LLM API key are required for end-to-end integration testing.

## Important limitations

Local portfolio demonstration, not a production multi-user purchasing system.
There is no login or tenant authentication; the configured user is a local
namespace. MemorySaver keeps chat in RAM and loses it on server restart, while
approved business data remains in PostgreSQL. SQL analytics supports a controlled
subset of SQL, not an arbitrary database console. Analytics group results and
list pages are capped. Ranking is relative to the selected offers and the
criteria supplied by the user; no independent supplier quality verification is
performed. Imports skip repeated identical normalized batches, not all possible
duplicate quotations. Research results are unverified until reviewed.

Never publish .env, hardcoded credentials or real supplier/customer records.
Keep the Streamlit server on localhost. Do not deploy this demo publicly as-is.
