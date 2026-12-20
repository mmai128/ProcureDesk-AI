# ProcureDesk dashboard update

Copy all contents into the existing procuredesk-cli directory. Replace app.py
and .streamlit/config.toml; add dashboard.py. Preserve your working config.py,
.env, graph.py and PostgreSQL database. Stop Streamlit before applying the update.

Start with:
    python -m streamlit run app.py

The pages use actual local database records. Overview counts all business data
for the configured demo user. List pages show up to 100 recent matching rows.
The quotation comparison is grouped by saved product and currency; it does not
assume exchange rates or that the cheapest quote is best overall.

This local portfolio demo has no authentication. Do not expose it publicly.
