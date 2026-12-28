# Business Logic Worksheet

Copy this file to `./engagements/<program>/notes/<feature>-worksheet.md` and fill one per high-value
feature (money, authority, tenant data, scarce inventory, account recovery, AI actions).

## 1. Header

| Field | Value |
|---|---|
| Program / asset | `<program> / <host/API/mobile app>` |
| Feature / workflow | `<checkout / invite / withdraw / refund / ...>` |
| Business / revenue model | `<e-commerce, marketplace, SaaS, fintech, booking, dating/social, ...>` |
| App type / interaction model | `<dating/social discovery, messaging/UCaaS, live/media, developer/cloud/AI, enterprise/IoT/health, ...>` |
| Domain / app-type pack(s) | `<e-commerce + dating from skills/artk-business-logic/references/business-domain-playbooks.md and app-type-playbooks.md>` |
| Critical flow ID / priority | `<checkout / critical>` — row in `workflow/business-coverage.json` |
| Business flow (end to end) | `<browse → cart → quote → pay → fulfil → return/refund>` |
| Source of truth / ledgers | `<order DB, payment gateway, inventory service, refund ledger>` |
| Business sources checked | `<pricing/help/terms/API docs/JS/mobile/disclosed reports; HackerOne program page/scope/Hacktivity; link or path>` |
| Tester / date | `<name> / YYYY-MM-DD` |
| Scope / policy notes | `<program URL, fetched date, policy version; rate limits, automation/account/data rules, exclusions>` |
| Roles / plans tested | `<anonymous, new user, member, owner, admin, support>` |
| Tenants / accounts | `A=<user/tenant>, B=<other user/tenant>, ...` |
| Evidence directory | `./engagements/<program>/evidence/<feature>/` |
| Session / captures | `./engagements/<program>/notes/session.json` (live secrets; not committed), HAR/Burp/raw sources |
| Harness spec / report | `./engagements/<program>/notes/<feature>-logic.json` → `evidence/<feature>/logic-report.json` |

## 2. Business model and actors

What does this feature do, who uses it, and where is the value (money, data, authority, access)?

| Actor | Auth state / role | Tenant | Plan / balance | Test account | Notes |
|---|---|---|---|---|---|
| A | owner | tenant-A | free | `a@example.test` | |
| B | member | tenant-B | paid | `b@example.test` | |
| admin | admin | — | — | — | |
| anon | none | — | — | — | |

## 3. Objects and identifiers

| Object | Identifier field(s) | Owner / tenant link | Endpoint(s) | Where IDs come from | Notes |
|---|---|---|---|---|---|
| Order | `order_id` | `user_id` | `GET/POST /api/orders/...` | response | |
| Coupon | `code` | global / tenant | `POST /api/coupons/redeem` | UI | |
| Invoice | `invoice_id` | tenant | `GET /api/invoices/{id}` | list | |
| Invite | `invite_id` | org | `POST /api/org/invites` | email | |

## 4. State machine

Draw or list states and transitions. Record server-side fields and side effects per transition.

```text
draft --pay--> paid --fulfil--> fulfilled --refund--> refunded
  |                |
  +--cancel------> cancelled
```

| From state | Action / endpoint | To state | Guard / precondition | Server-derived checks | Side effects | Tested? |
|---|---|---|---|---|---|---|
| draft | `POST /orders/{id}/pay` | paid | owner, amount matches quote | price from DB | charge, email, stock | ☐ |
| paid | `POST /orders/{id}/refund` | refunded | admin or owner per policy | refund ≤ captured | ledger, email | ☐ |

Hidden fields / server-derived values / async jobs:

- `<field or job>` — `<where seen, e.g. raw request, response, webhook>`

## 5. Invariants and abuse cases

| # | Invariant (must always hold) | Dishonest-user idea / attack | Test request / mutation | Actual result | Status (pass/fail/blocked) | Evidence file |
|---|---|---|---|---|---|---|
| 1 | Price/total is server-derived | Change `price`/`total`/`currency` to 0 or negative | `PATCH /cart` with `price=0` | | ☐ | |
| 2 | Coupon single-use per account | Reuse/replay/race redeem coupon | 10 concurrent redeems | | ☐ | |
| 3 | Refund ≤ captured payment | Refund twice or refund after cancel | `POST /refunds` x2 | | ☐ | |
| 4 | Member cannot approve own request | Call approve as requester | `POST /requests/{id}/approve` as B | | ☐ | |
| 5 | Tenant A cannot read/mutate tenant B | Swap IDs in path/body/list/export | A token + B object ID | | ☐ | |
| 6 | Revoked/expired access is terminal | Reuse old invite/token after removal | accept after revoke | | ☐ | |
| 7 | Seat/usage/quota enforced atomically | Parallel invites/joins or plan change | 10 concurrent accepts | | ☐ | |

Add rows for feature-specific invariants (shipping/tax/country, KYC tier, booking overlap,
auction bid increment, referral eligibility, AI credit/action limits, ...).

## 6. Input and trust-boundary matrix

| Field / input | Client-controlled? | Server-derived? | Sensitive? (money/role/state/owner) | Tested values | Result / evidence |
|---|---|---|---|---|---|
| `quantity` | yes | checked? | money/stock | `0`, `-1`, `1.5`, `1e9`, `NaN` | |
| `price` | UI yes | must be server | money | `0`, `-100`, `0.01` | |
| `role` | UI hidden | must be server | authority | `admin`, `owner`, `true` | |
| `currency` | yes | must be validated | money | `USD`, mixed currencies, lowercase | |
| `tenant_id` | header/body | must match session | tenant | A with B tenant | |
| `callback_url` | yes | SSRF/redirect check | server/redirect | internal URL, attacker URL | |

Extra techniques to try: duplicate JSON keys, alternate content types, arrays/objects/null,
mass assignment of extra fields, GraphQL aliases/fragments, old client/API version, HTTP method
swap, parser/normalization differences (case, whitespace, Unicode, plus aliases).

## 7. Authorization matrix (contextual)

Rows = actors; columns = actions × object scope. Record expected vs actual and verify with the
victim/test account state, not only HTTP status.

| Actor | Read own | Read other user | Read tenant B | Mutate own | Mutate other | Mutate tenant B | Admin action | Notes |
|---|---|---|---|---|---|---|---|---|
| anonymous | | | | | | | | |
| A (member) | | | | | | | | |
| A (owner) | | | | | | | | |
| B (other tenant) | | | | | | | | |
| admin | | | | | | | | |

Endpoints to cover: single object, list/search, batch/bulk, export/download, nested resources,
GraphQL node/edges, shared links, attachments, webhooks, old API versions.

## 8. Concurrency test log

For each target: sequential baseline first, then burst; verify state from both accounts.

| # | Operation / endpoint(s) | Hypothesis (invariant broken) | Technique (`h1`/`h2`/multi-endpoint) | Count | Status/body summary | State before → after | Duplicate effect | Evidence |
|---|---|---|---|---|---|---|---|---|
| 1 | `POST /coupons/redeem` | coupon redeemed twice | `race-tester --mode h1` | 20 | 5×200, 15×409 | 1 redemption → 5 | 5× | `race-coupon.jsonl` |
| 2 | `POST /wallet/withdraw` | double spend / over-withdraw | `race-tester --mode h2` | 20 | | | | |

Commands used:

```bash
# Merge per-actor HAR/Burp/raw captures; treat output as secret
python ~/.omp/agent/redteam-toolkit/tools/web/session-ingest.py \
  --har alice=alice.har --har bob=bob.har --burp admin=admin.xml \
  --base-url <url> --output ./engagements/<program>/notes/session.json \
  --extract-requests ./engagements/<program>/evidence/<feature>/raw

# Declarative sequence/matrix/race checks: baseline -> burst -> server-state verify
python ~/.omp/agent/redteam-toolkit/tools/web/logic-harness.py \
  --spec ./engagements/<program>/notes/<feature>-logic.json \
  --session ./engagements/<program>/notes/session.json --base-url <url> \
  --output ./engagements/<program>/evidence/<feature>/logic-report.json

# Standalone burst against one captured raw request
python ~/.omp/agent/redteam-toolkit/tools/web/race-tester.py \
  --request <raw-request-file> --url <url> --mode <h1|h2> --count 20 \
  --output <evidence.jsonl>
```

Record for each race: sequential baseline status/effect, burst status counts and timing spread,
success total, and **persisted** duplicate effects from both accounts (balance, ledger rows,
orders, audit entries). A `logic-harness.py` finding is only a candidate; confirm it on a fresh
session and rule out intended behavior. `{{run_id}}` keeps setup identifiers unique; use
`assert_count` over a server-side ledger/audit array where available.

Caution: keep burst sizes small (10–30) and within program limits; no destructive actions or real
funds; repeat to confirm determinism. `mode: "h2"` needs an HTTPS target and the `h2` package.
The bundled `lab/business-logic` benchmark (9/9 known flaws detected, 0 false positives on its
safe control, including multi-request refund/cancel and transfer races) validates the local tool
chain only, not remote labs or unknown targets.

## 9. Findings and triage

| Candidate | Class (logic/race/authz/parser/abuse) | Actor / tenant boundary | Impact (financial/data/authority/availability) | Repro steps / evidence | Duplicate check | Decision (report/chain/discard) |
|---|---|---|---|---|---|---|
| | | | | | | |

Validation checklist:

- ☐ Reproducible from a fresh session with minimal steps.
- ☐ Server-side state/side effect confirmed, not UI/cache only.
- ☐ Not intended behavior; checked docs/pricing/help/changelog.
- ☐ In scope; no out-of-scope assets, real user data, real funds or destructive writes.
- ☐ Duplicate search completed; distinct root cause/bypass documented.
- ☐ Evidence complete and redacted (raw requests/responses, timestamps, IDs, before/after).
- ☐ Harness candidate confirmed from fresh state; sequential baseline and persisted server-side/ledger effect recorded, not just burst status counts.
- ☐ Every invariant in this worksheet has a result and is synced to `workflow/business-coverage.json` (flow status is `completed`/`partial` with evidence or `blocked` after the bypass ladder).
- ☐ Report written with `templates/bug-bounty/report.md`.

## 10. Notes, retest, and cleanup

- Additional observations / open questions:
- Business model / source links / domain pack deviations:
- Harness spec, session (secret, redacted before sharing), coverage row and report paths:
- Test records created; cleanup performed / pending:
- Retest date and result:
