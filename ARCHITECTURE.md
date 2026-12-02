# Architecture

Flask handles forms, sessions, and route permissions. Jinja renders the pages, so the browser needs no JavaScript. SQLite keeps the data in one file and serializes writes, which lets claims and redemptions finish as transactions. A single application process can serve customers and the factory dashboard.

```mermaid
flowchart LR
    Owner["Factory owner"] -->|Issues codes and manages rewards| App["Flask and Jinja"]
    Owner -->|Prints one code per box| Box["Sealed box"]
    Box -->|Private code| Customer["Customer"]
    Customer -->|Claims code and redeems points| App
    App -->|Atomic claim and redemption writes| DB[("SQLite")]
```

| Table | What it stores |
| --- | --- |
| `customers` | Unique username, scrypt password hash, and nonnegative points balance. |
| `codes` | Unique SHA-256 code digest and, after a claim, the customer ID and UTC claim time. |
| `rewards` | Reward name, points cost, and availability. |
| `redemptions` | Customer and reward IDs, the original name and cost, request time, and optional collection time. |
| `attempts` | Counts per IP or account and UTC hour. Earlier windows are pruned when new attempts come in. |

## Claim and spend

The owner generates random 80-bit codes with Python's `secrets` module. The factory puts each code inside a sealed box. A claim normalizes the printed code, hashes it, and updates its database row only when the code exists and has no claimant. The balance credit is in the same transaction, so a second claim cannot create another credit. Invalid and used codes share the same response.

A redemption reads the current catalog entry inside a write transaction, checks that the displayed terms still match, deducts points only when the balance covers the cost, and inserts the redemption. If a database write fails, both writes roll back. The owner can then mark that redemption collected once.

## Access and abuse controls

Flask signs the session cookie with the configured secret. The app checks account role for protected routes and verifies a session-bound CSRF token before processing any form. Login and registration share a 30-attempt hourly IP ceiling. Claims have a 20-attempt hourly account ceiling and a 60-attempt hourly IP ceiling. A reverse proxy requires deliberate client IP configuration to keep those limits meaningful. Rotate the session secret along with the owner password when existing owner sessions need to be invalidated.
