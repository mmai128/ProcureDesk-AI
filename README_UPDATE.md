# ProcureDesk Streamlit update

Copy the contents of this update folder into the existing procuredesk-cli folder.
Replace app.py (if present), config.py and graph.py. Copy the hidden .streamlit folder too.
Do not overwrite your existing .env, database, schema.sql, or CLI files.

Edit the existing .env:
    GEMINI_MODEL=gemini-3.5-flash-lite

Then, in the same Python environment that already runs cli.py:

    python -m pip install -r requirements-streamlit.txt
    python -m streamlit run app.py

Open the local URL printed by Streamlit. No browser-based database setup or GitHub upload
is needed. If the local database is unavailable, the app remains usable for chat and
web research, but saving/retrieving database records is disabled until it reconnects.

Gemini calls use Flash-Lite with minimal thinking and shorter answers. Actual response time
depends on the model/API access, quota, internet and whether research tools are requested.
If your Gemini account does not allow Flash-Lite, change GEMINI_MODEL to an available
tool-capable model and restart the app. The app uses MemorySaver and loses chat memory on
process restart. Business data remains in local PostgreSQL. No actual orders or payments
are made. The model API and web research use the internet.

CLI remains available through python cli.py.
