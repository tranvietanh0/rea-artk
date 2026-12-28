# Business-Logic Lab (intentionally vulnerable, local only)

A dependency-free Python lab for verifying the business-logic tool chain end to end:
`session-ingest.py` (HAR capture -> actor session), `logic-harness.py` (invariants,
matrix and race bursts) and `race-tester.py` (HTTP/1.1 last-byte / HTTP/2 burst engine).

**This server is deliberately insecure. Bind it to localhost only; never expose it.**

## Files

| File | Purpose |
|---|---|
| `app.py` | Stateful JSON API over `ThreadingHTTPServer`; `--safe` enables fixed controls |
| `spec.json` | Harness spec with four invariant tests (IDOR, approval authz, mass assignment matrix, coupon race) |
| `benchmark.py` | Starts fresh vulnerable + safe servers, generates HAR captures, runs capture ingestion and both harness runs, then scores detection and false positives |

## Deliberate flaws (default mode)

| Flow | Flaw | Safe-mode fix |
|---|---|---|
| `POST /api/redeem` | Check-then-credit race around a single-use coupon; a deliberate sleep widens the window | Check, mark used and credit under one lock |
| `GET /api/orders/{id}` | Any authenticated user can read any order | Owner or admin only |
| `POST /api/orders/{id}/approve` | Any authenticated user can approve a pending order | Admin role required |
| `PATCH /api/me` | Mass assignment of `role` | Only `display_name`/`email` allowlisted |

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

- vulnerable server: 4/4 tests with findings (`idor-read-order`, `unauthorized-approve`,
  `mass-assignment-admin`, `coupon-race`); race burst allows 12/12 where baseline allows 1/1;
  wallet ledger shows `assert_count_mismatch` for the raced coupon.
- safe server: 0/4 tests with findings; race burst shows 1×200 and 11×409, matching the
  1-success sequential baseline.

Result from the local verification on this host (2026-12-28):

```text
vulnerable: PASS expected=4 detected=4 missed=0 false_positives=0 race_success=12 baseline=1 diverged=True
safe: PASS expected=0 detected=0 missed=0 false_positives=0 race_success=1 baseline=1 diverged=False
```

This benchmark validates capture ingestion, session/header handling, request replay,
race alignment and invariant evaluation against **known** flaws. It is not evidence that
the harness can discover unknown business rules automatically, and it does not substitute
for remote-lab or production validation. PortSwigger Web Security Academy, OWASP Juice Shop
and WebGoat were not run in this pass.

## Manual run

Start a lab server in one terminal:

```bash
# vulnerable
python ~/.omp/agent/redteam-toolkit/lab/business-logic/app.py --port 5099
# fixed control (separate terminal / port)
python ~/.omp/agent/redteam-toolkit/lab/business-logic/app.py --port 5100 --safe
```

The lab accounts are `alice` / `alice-pass-123`, `bob` / `bob-pass-123`, and
`admin` / `admin-pass-123`. Log in with `POST /api/login` to get bearer tokens, capture
each actor's traffic in a HAR (or provide headers with `--header`), then:

```bash
python ~/.omp/agent/redteam-toolkit/tools/web/session-ingest.py \
  --har alice=alice.har --har bob=bob.har --har admin=admin.har \
  --base-url http://127.0.0.1:5099 --output ./session.json \
  --extract-requests ./raw-requests

python ~/.omp/agent/redteam-toolkit/tools/web/logic-harness.py \
  --spec ~/.omp/agent/redteam-toolkit/lab/business-logic/spec.json \
  --session ./session.json --base-url http://127.0.0.1:5099 \
  --output ./report.json
```

Add `--only coupon-race` to run one test, or `--fail-on-finding` to return exit code 3
when any invariant fails. Treat `session.json`, raw requests and reports as sensitive
until secrets are removed.
