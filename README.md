# Box Rewards

Box Rewards is a customer loyalty app for a factory that sells packaged products. The factory prints a unique code inside each sealed box. A customer signs in, enters the code, and earns 10 points. They can spend their points on a reward and show the redemption number at the factory to collect it.

The factory owner uses a separate dashboard to issue printable code batches, set reward prices and availability, and mark rewards as collected. The dashboard shows how many codes have been issued or claimed and how many rewards are waiting for collection.

## Screenshots

Both screenshots show the running app with sample data. The customer claimed four boxes, requested two rewards, and collected one of them.

### Customer rewards

The customer can check their balance, claim a box code, browse rewards, and see which redemptions are ready for collection.

![Customer rewards page showing a 20-point balance, the claim form, the reward catalog, and two redemptions](docs/screenshots/customer.png)

### Factory dashboard

The owner can issue more codes, update the catalog, and mark an item collected from the queue.

![Factory dashboard showing eight issued codes, four claimed codes, one pending collection, and one completed collection](docs/screenshots/owner.png)

## How it works

- **Proof of purchase.** The sealed-box code is the customer's evidence of purchase. The first account to submit a valid code gets the points.
- **Code reuse.** The database stores a digest of each code. A claim records the customer and adds points in one transaction, so even simultaneous submissions credit a code only once.
- **Redemption.** The app checks the current reward price and the customer's balance before deducting points and creating a request. The owner confirms collection in the dashboard.

The app uses Python 3.11+, Flask 3.1, Jinja templates, SQLite, and HTML/CSS. It serves the customer and owner screens from the same Flask app.

## Run locally

Run these commands from the project folder in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:OWNER_PASSWORD = python -c "import secrets; print(secrets.token_urlsafe(18))"
$env:OWNER_PASSWORD
$env:COOKIE_SECURE = '0'
.\.venv\Scripts\python.exe -m flask --app app run
```

Open [Box Rewards on localhost](http://127.0.0.1:5000). The owner username is `owner`. Use the password displayed in PowerShell. The first run creates `instance/loyalty.sqlite`.

Keep both generated values private. The commands generate fresh values each time. To restart with the same owner password and sessions, reuse the original environment values. See [`.env.example`](.env.example) for the configuration names and placeholders.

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

The demo runs locally. For public hosting, use HTTPS, set `COOKIE_SECURE=1`, use a production WSGI server, and keep the SQLite file on persistent storage.

## Project notes

- [Assumptions](ASSUMPTIONS.md)
- [Architecture](ARCHITECTURE.md)
- [AI work log](AI_LOG.md)
