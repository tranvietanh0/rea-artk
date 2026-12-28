# Business-Logic Lab (intentionally vulnerable, local only)

A dependency-free Python lab for verifying the business-logic tool chain end to end:
`session-ingest.py` (HAR capture -> actor session), `logic-harness.py` (invariants,
matrix, baseline-vs-burst and multi-request H1 race bursts) and `race-tester.py`
(HTTP/1.1 last-byte / HTTP/2 burst engine).

**This server is deliberately insecure. Bind it to localhost only; never expose it.**

## Files

| File | Purpose |
|---|---|
| `app.py` | Stateful JSON API over `ThreadingHTTPServer`; `--safe` enables fixed controls |
| `spec.json` | Harness spec with nine invariant tests: IDOR, approval authz, mass-assignment matrix, coupon race, over-refund, refund-before-approval, cancel-after-approval, transfer TOCTOU race and multi-request refund/cancel race |
| `benchmark.py` | Starts fresh vulnerable + safe servers, generates HAR captures, runs capture ingestion and both harness runs, then scores detection and false positives |

## Deliberate flaws (default mode)

| Flow | Flaw | Safe-mode fix |
|---|---|---|
| `POST /api/redeem` | Check-then-credit race around a single-use coupon; a deliberate sleep widens the window | Check, mark used and credit under one lock |
| `GET /api/orders/{id}` | Any authenticated user can read any order | Owner or admin only |
| `POST /api/orders/{id}/approve` | Any authenticated user can approve a pending order | Admin role required |
| `PATCH /api/me` | Mass assignment of `role` | Only `display_name`/`email` allowlisted |
| `POST /api/orders/{id}/refund` | Pending orders are refundable and refunds may exceed the order amount/remaining balance | Require approved status and cap by remaining refundable amount |
| `POST /api/orders/{id}/cancel` | Owner/admin can cancel an approved order | Only pending orders can be cancelled |
| `POST /api/transfer` | TOCTOU between balance check and debit/credit enables concurrent double-spend | Check and mutate sender/recipient balances and ledger atomically under one lock |
| `POST /api/orders/{id}/refund` + `/cancel` | Concurrent refund and cancel can both succeed on one pending order | State-guarded transitions; only one succeeds |

The lab also exposes `POST /api/login` and `POST /api/admin/coupons` for test setup, and
`GET /api/wallet` as server-side ledger evidence.

## Run the benchmark

```bash
python ~/.omp/agent/redteam-toolkit/lab/business-logic/benchmark.py
python ~/.omp/agent/redteam-toolkit/lab/business-logic/benchmark.py \
  --output ./benchmark-summary.json --artifacts-dir ./benchmark-artifacts
```

`--artifacts-dir` keeps generated HARs, `session.json`, raw exported requests, harness
reports and server logs for inspection; those artifacts contain throwaway lab tokens.
Without it, files are created in a temporary directory and removed.

Expected result on a healthy local run:

- vulnerable server: 9/9 tests with findings (`idor-read-order`, `unauthorized-approve`,
  `mass-assignment-admin`, `coupon-race`, `refund-over-amount`, `refund-pending-order`,
  `cancel-approved-order`, `transfer-race`, `refund-cancel-race`). Race burst successes:
  coupon 12/12 vs 1/1 baseline; transfer 2/2 vs 1/1 baseline; multi-request refund/cancel
  4/4 against `max_success: 1`. Wallet ledger assertions catch duplicate coupon, refund
  and transfer effects.
- safe server: 0/9 tests with findings; each race allows one success: coupon 1x200 + 11x409
  (matching its baseline), transfer 1x200 + 1x409 (matching its baseline), and
  multi-request refund/cancel 1 success + 3x409.

Result from the local verification on this host (2026-12-28):

```text
vulnerable: PASS expected=9 detected=9 missed=0 false_positives=0 race_success=12 baseline=1 diverged=True
  race coupon-race: ok=True success=12 baseline=1 diverged=True statuses={'200': 12} multi=False
  race refund-cancel-race: ok=True success=4 baseline=None diverged=None statuses={'200': 4} multi=True
  race transfer-race: ok=True success=2 baseline=1 diverged=True statuses={'200': 2} multi=False
safe: PASS expected=0 detected=0 missed=0 false_positives=0 race_success=1 baseline=1 diverged=False
  race coupon-race: ok=True success=1 baseline=1 diverged=False statuses={'200': 1, '409': 11} multi=False
  race refund-cancel-race: ok=True success=1 baseline=None diverged=None statuses={'409': 3, '200': 1} multi=True
  race transfer-race: ok=True success=1 baseline=1 diverged=False statuses={'200': 1, '409': 1} multi=False
```

This benchmark validates capture ingestion, session/header handling, request replay,
race alignment (including multi-request state collisions) and invariant evaluation against
**known** flaws. It is not evidence that the harness can discover unknown business rules
automatically, and it does not substitute for remote-lab or production validation.
PortSwigger Web Security Academy, OWASP Juice Shop and WebGoat were not run in this pass.

## Manual run

Start a lab server in one terminal:

```bash
# vulnerable
python ~/.omp/agent/redteam-toolkit/lab/business-logic/app.py --port 5099
# fixed control (separate terminal / port)
python ~/.omp/agent/redteam-toolkit/lab/business-logic/app.py --port 5100 --safe
```

The lab accounts are `alice` / `alice-pass-123`, `bob` / `bob-pass-123`,
`carol` / `carol-pass-123`, `dave` / `dave-pass-123`, and `admin` / `admin-pass-123`.
Refund tests use `carol` and the transfer race uses `dave` so wallet assertions stay
independent in the full spec. Log in with `POST /api/login` to get bearer tokens, capture
each required actor's traffic in a HAR (or provide headers with `--header`), then:

```bash
python ~/.omp/agent/redteam-toolkit/tools/web/session-ingest.py \
  --har alice=alice.har --har bob=bob.har --har carol=carol.har \
  --har dave=dave.har --har admin=admin.har \
  --base-url http://127.0.0.1:5099 --output ./session.json \
  --extract-requests ./raw-requests

python ~/.omp/agent/redteam-toolkit/tools/web/logic-harness.py \
  --spec ~/.omp/agent/redteam-toolkit/lab/business-logic/spec.json \
  --session ./session.json --base-url http://127.0.0.1:5099 \
  --output ./report.json
```

Add `--only refund-cancel-race` to run one test, or `--fail-on-finding` to return exit
code 3 when any invariant fails. The `refund-cancel-race` test uses a `requests` list
(`refund` and `cancel` variants) instead of a single `request`; the harness sends them
round-robin under last-byte sync and reports per-variant `by_request` counts. Treat
`session.json`, raw requests and reports as sensitive until secrets are removed.
