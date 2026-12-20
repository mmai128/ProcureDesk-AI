# Apply the complete portfolio upgrade

Use the existing **procuredesk-cli** folder with the working dashboard update.
Stop Streamlit with Ctrl+C. Download the ZIP into Downloads and extract its
contents into the existing folder, not a new project.

```powershell
cd "$env:USERPROFILE\Downloads\ProcureDesk_CLI\procuredesk-cli"
Expand-Archive -Path "$env:USERPROFILE\Downloads\ProcureDesk_Portfolio_Update.zip" -DestinationPath "." -Force
python apply_portfolio_update.py
python -m pip install openpyxl
python -m streamlit run app.py
```

The installer patches the existing dashboard app, tools and graph without
replacing config.py, .env, db.py or schema.sql. It checks the expected original
code before editing; if a file differs, it stops and prints which one. Existing
files it edits are backed up to a system temporary folder. It is safe to invoke the
installer again after a successful run (no changes are repeated).

The update also creates the GitHub README, updates the example environment file
with placeholders, extends requirements and updates .gitignore. No repository
is created or published automatically.

Test the pages with your actual database:
- "How many offers and suppliers are saved?"
- "Show the 5 cheapest office chair offers in EGP."
- "Show total approved purchase value by supplier in EGP."
- Check SQL query details, Analytics, Import quotes, and Supplier ranking.
- Import only reviewed demo data. Excel support requires openpyxl.
- Verify your existing offers and purchase requests remain accessible.
- Run python -m unittest test_portfolio_update -v.

Before uploading, inspect git status and check that no secrets are already
tracked: git ls-files -- .env .streamlit/secrets.toml
If that command lists a secret file, stop before pushing. Ignoring a file does
not remove it from existing history. Also inspect config.py for hardcoded keys.
The app is localhost-only and is not a public multi-user system.
