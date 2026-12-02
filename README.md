# Box Rewards

A loyalty program for a factory that sells boxed products. Customers register, enter the code printed inside a sealed box, and exchange their points for rewards. The factory owner generates code batches, manages the catalog, and tracks collections.

**Stack:** Python 3.11+, Flask 3.1, Jinja, SQLite, and plain HTML/CSS.

## Run locally

From this folder in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:OWNER_PASSWORD = python -c "import secrets; print(secrets.token_urlsafe(18))"
$env:OWNER_PASSWORD
$env:COOKIE_SECURE = '0'
.\.venv\Scripts\python.exe -m flask --app app run
```

Open http://127.0.0.1:5000. The first run creates `instance/loyalty.sqlite`. Keep the generated credentials private. Use the same secret key and owner password across restarts if you want to preserve existing sessions and owner credentials. The commands above generate fresh values when rerun.

## Demo

1. Sign in as `owner` with the generated password. Add a reward costing 10 points, generate two box codes, and copy the batch.
2. Sign out and create a customer account. Claim one code and check that the balance rises to 10. Enter the same code again and check that the balance stays at 10.
3. Redeem the reward. The balance drops to zero and the account shows a redemption number.
4. Sign back in as the owner. Check the code totals and mark the redemption collected. The customer can see the updated status on their next visit.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

The tests use temporary databases. They cover the customer and owner workflow, code reuse across accounts, concurrent claims and redemptions, form and role checks, claim limits, and a price change while the customer has the old offer open.

Hosted demo: unavailable. The Flask command above serves a local demo. For public hosting, use HTTPS, set `COOKIE_SECURE=1`, use a production WSGI server, and keep the SQLite file on persistent storage.

- [Assumptions](ASSUMPTIONS.md)
- [Architecture](ARCHITECTURE.md)
- [AI work log](AI_LOG.md)
