# Business Logic & Race Conditions — Bug Bounty Field Methodology

Target-specific logic is where bug bounty payouts concentrate and where scanners/AI are weakest.
PortSwigger describes logic flaws as flaws in design and implementation that produce unintended
behavior; OWASP's 2025/2026 Business Logic Security guidance is blunt: generic scanners miss them
because they do not know the application's business rules. This guide is the hands-on workflow for
finding those flaws, proving them safely, and writing them up so triage accepts them.

Read this with the worksheet at `templates/bug-bounty/business-logic-worksheet.md`, the
business-first research reference and vertical packs at
[`../../skills/artk-business-logic/references/business-domain-playbooks.md`](../../skills/artk-business-logic/references/business-domain-playbooks.md),
app-type surfaces and invariants at
[`../../skills/artk-business-logic/references/app-type-playbooks.md`](../../skills/artk-business-logic/references/app-type-playbooks.md)
(including dating/social discovery, live/media, messaging/UCaaS, developer/cloud/AI and
enterprise/IoT/health), the HackerOne research snapshot and program-mining workflow at
[`../../skills/artk-business-logic/references/hackerone-program-research.md`](../../skills/artk-business-logic/references/hackerone-program-research.md),
the flow/invariant coverage tracker at `templates/bug-bounty/business-coverage.json`
(copy to `workflow/business-coverage.json`), and the end-to-end program workflow in
`methodology/bug-bounty.md`.

## Why this class pays

- **Scanners test patterns, not invariants.** Nuclei/DAST know `payload` shapes; they do not know
  that a coupon can be redeemed twice, a refund can exceed the charge, or a member can approve
  their own invoice.
- **AI report volume is up, valid high-signal reports are the differentiator.** HackerOne's
  November 2026 update reports a 100%+ surge in AI-assisted submissions and record Q3 2026
  volume; triage teams are rejecting impact-free, vague or fabricated findings.
- **Business logic + access control + chaining** produce high-impact findings that need a human
  to understand the product. Use AI to speed coding, recon and report editing — not as an oracle.
- WSTG's Business Logic section (14.0–14.11) is the baseline test coverage standard. Map findings
  to it and to OWASP API Top 10 2023 (API1/API3/API5/API6 are common overlap).

## The mental model: actor → object → action → state → invariant

Before touching a request, write down:

1. **Actors** — anonymous, new user, normal user, second user, org owner/member, tenant B, support,
   admin, API key or OAuth app; include auth state and tenant.
2. **Objects** — order, cart, coupon, wallet, invoice, booking, invite, API key, file, report,
   tenant, subscription, seat, credit, profile, match, conversation/media, device. Record
   every ID and where it comes from.
3. **Actions** — create, update, cancel, approve, pay, refund, redeem, invite, export, transfer,
   withdraw, retry, verify, upgrade, downgrade, delete, restore.
4. **State** — server-side status values, history, async jobs, hidden form fields, caches,
   external payment provider state, webhooks.
5. **Invariants** — the rules that must always hold. If an invariant is not written down, no test
   can falsify it.

### The "dishonest user" exercise

For each feature, narrate how a self-interested customer would abuse it while still using normal
UI/API flows:

- "I want the product without paying"; "I want a refund twice"; "I want my org to have more
  seats than I paid for"; "I want to read another tenant's invoice"; "I want my invite to stay
  valid after I was removed"; "I want my trial to never end"; "I want the AI action to run with
  another user's permissions".

Turn each sentence into an invariant and a test request. The worksheet template has fields for
this; fill one worksheet per high-value feature, not one per target.

## Phase 0 — Scope, accounts, and evidence setup

- Read the program policy and in-scope asset list; note rate limits, prohibited actions, required
  test-account prefixes, bounty table and duplicate rules. Standing rights still apply; program
  policy controls what is *paid* and what causes noise.
- Create isolated test accounts: at least A and B in different tenants/orgs; use allowed email
  aliases; never use another person's account or real payment instrument.
- Capture the happy path first with `mitmproxy`, browser devtools or raw `curl`. Save raw requests
  and responses under `./engagements/<target>/evidence/`.
- Capture each actor separately (HAR 1.2, Burp XML item export, or raw HTTP files/directories) and
  merge them into an actor-aware session with `tools/web/session-ingest.py`:
  `--har alice=alice.har --har bob=bob.har --burp admin=admin.xml --base-url https://app.example.com
  --output ./engagements/<target>/notes/session.json --extract-requests ./engagements/<target>/evidence/raw`.
  The session file and raw exports hold live Cookie/Authorization/CSRF values: keep them out of
  git, use restrictive permissions, and redact before attaching evidence.
- Note all server-side values in responses/requests: internal IDs, price, total, coupon code,
  role, tenant/owner IDs, status, timestamps, idempotency keys, webhook signatures.

## Phase 0.5 — Research the business domain

Do not start from parameter fuzzing. Build a business model from the target's own promises and
observed flows, then translate it into invariants and tests. Use the protocol and domain packs
in [`business-domain-playbooks.md`](../../skills/artk-business-logic/references/business-domain-playbooks.md),
the app-class surfaces in [`app-type-playbooks.md`](../../skills/artk-business-logic/references/app-type-playbooks.md),
and (for HackerOne targets) the live program-mining workflow in
[`hackerone-program-research.md`](../../skills/artk-business-logic/references/hackerone-program-research.md).
For dating/social-discovery apps, read App-type 1: matching consent, proximity/location
privacy, private media, block/unmatch/deactivation, verification/moderator authz and premium
entitlements are the priority surfaces; its snapshot notes that Tinder's fetched policy values
non-public data exposure, account takeover, editing another user's data, forcing a match and
precise location exposure above paywall bypass, while POF's fetched policy is invitation-only
and bans automated testing.

- **Classify the business.** What is sold or granted, who pays whom, what is the unit of value
  (order, subscription, seat, booking, credit, wallet, entitlement), and which providers hold
  state (payment, KYC, shipping, SSO/SCIM, webhooks, AI/tool APIs)?
- **Mine business sources.** Landing/pricing/plans, help center/FAQ, terms, refund/return/
  cancellation/shipping policies, onboarding emails, API/OpenAPI/GraphQL docs, JS bundles,
  mobile/legacy clients, changelog/status page and disclosed reports. Compare the published
  rule with what the live API enforces.
- **Trace every value flow.** For each critical flow record actors/tenants, objects, entry
  points, server-side source of truth/ledger, states and transitions (including failure, cancel,
  expiry, retry, dispute, revoke), side effects and async integrations. Example e-commerce flow:
  `cart → quote → checkout → payment authorize/capture → order → fulfil/ship → deliver →
  return → refund → reconciliation`; SaaS: `org → invite/seat → subscription → usage/credit →
  invoice → cancel/export`; fintech: `deposit → available balance → transfer/withdraw → fee/FX →
  refund/chargeback → statement`.
- **Select domain and app-type pack(s).** E-commerce, marketplace, SaaS, fintech, booking,
  logistics, social/creator/gaming, AI or other verticals; then add the app-type pack
  (dating/social discovery, social/live/adult, messaging/UCaaS, media, travel, delivery,
  developer/cloud/AI, enterprise/IoT/health). Combine packs when the product crosses models.
- **Program-policy mining for HackerOne targets.** Read the live program page, `policy_scopes`,
  policy version/history, exclusions, Hacktivity, response/signal expectations and required
  headers; record URL, fetched date, policy version and automation/account/data constraints
  in `business/model.md` and the worksheet header. The 2026-12-28 program snapshot, directory
  filter URLs, category examples and mining checklist are in
  [`hackerone-program-research.md`](../../skills/artk-business-logic/references/hackerone-program-research.md).
  Re-check live pages; never treat the snapshot as current scope or eligibility.
- **Write the artifacts.** Put the overview in `business/model.md`; initialize
  `workflow/business-coverage.json` with one row per critical flow and its falsifiable
  invariants (value/payment, entitlement/authority, ownership/tenant, lifecycle/time,
  concurrency/idempotency, privacy/compliance) plus dishonest-user hypotheses.
- **Coverage rule.** A critical flow is closed only when every invariant has an outcome and
  evidence, or is `blocked` after the bypass ladder; `skipped` only with a concrete
  target-specific reason (for example, a static asset with no business state). Generic
  parameter tests do not close a flow.

## Phase 1 — Map the feature and state machine

Inventory features from docs, help center, onboarding, pricing pages, changelog, JavaScript
bundles, mobile app flows and API specs. Prioritise features that move money, PII, authority or
scarce inventory.

For each feature record:

- entry points: UI action, REST/GraphQL endpoint, webhook, background job, export/import, mobile
  API, old API version, partner endpoint;
- preconditions: role, plan, tenant, balance, state;
- server-side derived values vs client-supplied values;
- state transitions and who may trigger each transition;
- async lag: email delivery, payment settlement, search indexing, cache invalidation;
- side effects: ledger entry, email/SMS, stock decrement, seat count, audit log, third-party call.

Draw the state machine in the worksheet. For example an order: `draft → awaiting_payment →
paid → fulfilled → refunded/cancelled`; a withdrawal: `requested → pending_kyc → approved →
sent`; an invite: `created → sent → accepted/revoked/expired`.

## Phase 2 — Build the invariant catalogue

Every feature has invariants; write them explicitly and give each one a test:

| Invariant | Typical bug when broken |
|---|---|
| Price/total is derived server-side from trusted product data | Client edits `price`, `total`, `discount`, currency or tax |
| Money never becomes negative | Negative quantity/amount produces credit or reverses transfer |
| Refund/return ≤ captured payment | Partial refund replay or cancellation after fulfilment |
| Coupon/gift card single-use and scope-bound | Concurrency, replay, stacking, self-referral, account swap |
| State transitions follow allowed graph | Skip payment, approve own request, ship before verification |
| Ownership/tenant/role checks apply to every object and field | BOLA/BFLA, mass assignment, nested/batch/export bypass |
| Seat/usage/quota limits hold across users and time | Invite/join race, stale counters, workspace switcher bypass |
| Rate/side-effect limits are per identity and object | `X-Forwarded-For` rotation, case/path variants, retries |
| One action = one effect (idempotency) | Double-redeem, double-send, duplicate webhook processing |
| Deleted/revoked/expired state is terminal for access | Old tokens/links, caching, backups, soft-delete restore |

Add domain-specific invariants: shipping address vs billing country, age/eligibility, KYC tier,
booking overlap, delivery radius, tax jurisdiction, insurance/claim limits, referral eligibility,
auction bid increments, vote once per election, subscription proration.

## Phase 3 — High-yield test families

### 1. Client-controlled values and trust boundaries

Intercept every request and ask: does the server re-derive this value from the DB/session?

- Field names to probe: `price`, `unit_price`, `total`, `subtotal`, `discount`, `coupon`,
  `amount`, `fee`, `tax`, `shipping`, `currency`, `quantity`, `role`, `roles`, `is_admin`,
  `is_verified`, `permissions`, `user_id`, `owner_id`, `tenant_id`, `org_id`, `account_id`,
  `status`, `state`, `plan`, `credits`, `balance`, `trial_end`, `expires_at`, `callback_url`,
  `success_url`, `webhook_url`, `idempotency_key`, `payment_method`, `metadata`.
- Try extra fields (mass assignment), alternate content types (JSON vs form vs query), duplicate
  JSON keys (`{"amount":1,"amount":-1}`), arrays/objects where strings are expected, `null`,
  omitted fields, string numbers, booleans.
- Compare old mobile/API versions: older clients often send authoritative price/role/status values.
- Check GraphQL input objects, aliases, fragments and mutation variables for fields the UI never
  exposes.

### 2. Numeric and business-rule edge cases

Test at boundaries and across combinations, not just injection payloads:

- `0`, negative, decimal/fractional units, huge integers, `1e9`, `NaN`, `Infinity`, numeric strings
  with whitespace/signs/leading zeros, scientific notation, overflow/underflow, rounding.
- Price/quantity: zero-price item, negative quantity, fractional quantity, multiple coupons,
  stacking rules, coupon case/whitespace variants, expired/reused coupon, coupon from another
  product/tenant, apply after price change, remove one item from a multi-item discount.
- Currency: two currencies in one cart/order, currency exponent (JPY vs USD vs crypto), client
  currency vs account currency, exchange-rate rounding, refund in a different currency.
- Limits: exactly max, max+1, repeated at interval boundaries, per-account vs per-tenant vs
  per-IP counters, quota bypass by switching workspace/API key/version.
- Denial of inventory: hold/reserve items or seats without paying (WSTG-BUSL-11), mass add-to-cart
  or booking holds, release logic bypass.

### 3. Workflow and state-machine abuse

- Skip a step: call fulfilment/approval/transfer directly without payment, verification, KYC,
  ownership or MFA; change method/version/path to hit handler directly.
- Replay a completed step: reuse the same token, order ID, payment callback, webhook, invite,
  verification request, or idempotency key.
- Reorder steps: cancel then refund, refund then fulfil, upgrade then downgrade, invite before
  validation, accept after revoke/expiry.
- Race/parallel states: see next section; also test simultaneous cancel + pay, invite + remove,
  change email + password reset, role downgrade + admin action.
- Cross-flow borrowing: endpoints from another role/tenant, legacy/deprecated versions, batch
  endpoints, alternative APIs (REST/GraphQL/gRPC/mobile), internal callbacks, export/import jobs.
- Partial state: abandoned checkout, partial KYC, partial refund, failed payment, pending invite,
  then continue from a different account/tenant.

### 4. Authorization and ownership (contextual)

- Build the full actor × action × object matrix and test each cell, not just the happy path.
- Horizontal: second account/tenant reads or mutates IDs in path/query/body/headers; test nested
  resources, list/search/export/download endpoints, attachments, GraphQL node IDs, shared links.
- Vertical: normal user calls admin/staff endpoints; change HTTP method; internal headers
  (`X-Forwarded-*`, `X-Original-URL`, `X-Rewrite-URL`, `X-User-Id`, `X-Tenant`); admin UI-only
  checks; feature flags; hidden endpoints.
- Mass assignment / property-level auth: set role, owner, tenant, tenant membership, verified,
  balance, permissions; compare response and persisted state.
- Invite/share/impersonation/support access: who can join a tenant, what role they get, whether
  removing them invalidates sessions/tokens, whether a share link is bound to the object/role.
- Blind authorization bugs: don't rely on status codes; verify state changes and side effects in
  the victim/test account (creation, email, balance, row count, audit log).

### 5. Concurrency and race conditions

Hypothesis: two or more requests can pass a check before any of them records the effect.
Prime targets: redeem coupon/gift card, transfer/withdraw balance, place order/decrement stock,
reserve seat/booking, verify OTP/MFA, apply discount, cast vote, follow/like, claim reward,
create account with same email/username, accept invite, change role, rotate/reset token, retry a
webhook/payment. Also check **multi-endpoint** collisions: `checkout` and `coupon apply`;
`withdraw` and `change bank account`; `invite` and `remove member`.

Techniques, in order of practicality:

1. **Baseline sequential test** — confirm the second sequential request is rejected / no duplicate
   effect. If sequential already succeeds, you have a logic bug, not a race.
2. **HTTP/1.1 last-byte synchronization** — open one connection per request, send every byte
   except the final request/body byte, then send all final bytes back-to-back. The server holds
   each request in its parser until the last byte, reducing jitter. Our
   `tools/web/race-tester.py --mode h1` implements this.
3. **HTTP/2 single-write / single-packet attempt** — multiplex 20–30 streams on one connection and
   write all frames in one `sendall` (ideally within one or few TCP packets). Use
   `race-tester.py --mode h2`; for very large headers/bodies the TCP stack may split packets, so
   repeat and compare against sequential results.
4. **Multi-endpoint alignment / connection warming** — warm connections in advance, send a
   delay/slow request on one endpoint to widen the race window while firing the colliding request
   on another; use separate connections per stream. Turbo Intruder supports gated requests;
   `race-tester.py` is for same-request bursts, so write a small asyncio script for multi-endpoint
   timing.
5. **Partial-construction races** — collision during account/session/resource creation before
   final initialization; test registration + password reset, invite accept + role update, OAuth
   callback + account link.
6. **Post-race state verification** — never report from status codes alone. Re-read balance,
   orders, coupons, members, seats, audit logs from both accounts; quantify duplicated effect
   (e.g. 5 successes out of 20 attempts). Repeat to show consistency.

Practical cautions:

- Stay within program rate limits; 10–30 requests per burst is usually enough. Do not run
  unbounded loops against production.
- Make the race window reproducible but do not perform destructive actions or real monetary
  transfers beyond program rules; use minimum test credits/accounts.
- `race-tester.py` sends the same parsed request N times and records status, body hash, preview
  and timing. It does **not** prove vulnerability; compare its result with the sequential baseline
  and verify the server-side effect.

```bash
# Capture a raw request from Burp/Caido (including headers + body) into redeem.txt
python ~/.omp/agent/redteam-toolkit/tools/web/race-tester.py \
  --request redeem.txt --url https://api.example.com/redeem \
  --mode h1 --count 20 --output race-redeem.jsonl --insecure
# HTTP/2 target (h2 package required; installed on this host)
python ~/.omp/agent/redteam-toolkit/tools/web/race-tester.py \
  --request redeem.txt --url https://api.example.com/redeem \
  --mode h2 --count 20 --output race-redeem-h2.jsonl
```

#### Session-driven baseline, burst, and ledger verification

`tools/web/logic-harness.py` wraps `race-tester.py` and adds the state handling a real race test
needs. Write declared invariants in a JSON (or YAML with PyYAML) spec; start from
`templates/bug-bounty/logic-harness-spec.json`:

```bash
python ~/.omp/agent/redteam-toolkit/tools/web/logic-harness.py \
  --spec ./engagements/<target>/notes/coupon-race.json \
  --session ./engagements/<target>/notes/session.json \
  --base-url https://app.example.com \
  --output ./engagements/<target>/evidence/coupon-race-report.json
```

What it runs and records:

- **Sequence tests** (`kind: "sequence"`) execute ordered `setup` → `steps` → `verify` requests.
  Steps select an actor from the session and support URL paths/query, JSON/form/raw bodies,
  per-step headers, `json:path` / `header:` extraction into `{{variables}}`, `expect_status`,
  `assert_json`, and `assert_count` over returned arrays (for example wallet ledger rows filtered
  by `kind` and `ref`).
- **Race tests** (`kind: "race"`) run setup, then an optional sequential `baseline` request,
  then `count` synchronized requests using `mode: "h1"` (last-byte sync) or `"h2"` (single-write
  TLS; requires the `h2` package), then `verify`. `max_success` bounds acceptable successful
  statuses; baseline-vs-burst status divergence is reported separately. `{{run_id}}` creates a
  unique identifier per run/variant so setup resources do not collide across repeats.
- **Multi-request races** replace `request` with `requests: [reqA, reqB, ...]` to collide
  different actions/states (for example refund and cancel on one pending order). They support
  `mode: "h1"` only, send variants round-robin across `count` (default and minimum = number of
  variants), reject `baseline`, and rely on `max_success` plus `verify`. Reports include
  `by_request` status/success counts and `request_index` on each record.
- **Matrix tests** (`matrix: {actors: [...], vars: {...}}`) expand the Cartesian product, rerun
  setup per variant, and aggregate variant findings in one report.
- Reports contain status counts, success totals, timing min/median/max, baseline comparison,
  invariant/verification findings, sample responses with Authorization/Cookie/Set-Cookie headers
  redacted, and a per-test summary. Exit code is 0 normally, 2 on harness/config/input error, and
  3 with `--fail-on-finding` when any finding is recorded.
- The harness checks only the invariants you declare. It cannot infer a business rule or prove
  exploitability: findings are candidates. Confirm on a fresh session, check intended behavior
  against docs/policy, and verify persisted server-side state from both accounts.

`lab/business-logic/` contains an intentionally vulnerable local API (nine planted flaws across
authorization, economic, state-machine and race classes), a fixed `--safe` control, and
`benchmark.py`, which generates real actor HAR files, runs capture ingestion and both harness
passes, and scores detection and false positives. See `lab/business-logic/README.md`.
The benchmark validates the tooling on known local flaws; it is not automatic discovery and is
not a remote-lab or production benchmark.

### 6. Parsers, normalization and identity discrepancies

- Email: `user+tag@`, case, trailing dot in domain, Unicode lookalikes/homoglyphs, quoted local
  part, whitespace, multiple address parsing between signup, invite, password reset and billing.
- Path/URL: trailing slash, `%2e%2e`, double encoding, path case, semicolon, host header,
  absolute URI, query precedence vs body, JSON duplicate keys, parameter pollution.
- Identity fields: username uniqueness case-insensitivity, phone normalization, Unicode
  normalization, SSO email domain matching, OAuth email linking without verification.

### 7. Abuse, economics, and value-dispensing

- Trial reset via new account/device/tenant, referral self-invites, promo stacking, free credits
  transfer between accounts, subscription pause/resume proration, downgrade/upgrade loops.
- Payment/refund: change amount after approval, refund more than paid, refund after chargeback,
  reuse payment intent/callback, unsigned webhooks, test-vs-live mode confusion, currency
  confusion, receipt/invoice tampering, payout/KYC tier bypass.
- Resource abuse with business impact: unlimited SMS/email/invite/export/download, storage quota
  bypass, seat over-provisioning, denial of inventory, premium feature gating bypass. Only report
  when there is a concrete security/economic impact, not merely a rate limit wish.

### 8. Integrations, async jobs, files, and AI features

- Webhooks/callbacks: verify signature, timestamp, nonce, retry/idempotency; replay an old
  callback against another tenant/order; use callback URL fields for SSRF/open redirect.
- Imports/exports: CSV formula injection, zip/archive traversal, formula/ID injection into
  exports, large-file/quota bypass, stored XSS in rendered previews.
- Outbound fetches: URL preview, image/PDF rendering, import-from-URL, webhook test, SSO metadata
  URL — test for SSRF/cloud metadata and redirects.
- AI features: paywall/credit bypass, prompt injection altering workflow or tool calls, RAG
  leakage across tenants, agent actions with excessive privileges, model/token billing abuse.
  Treat AI output as untrusted; verify server-side state.

## Phase 4 — Execution loop per feature

Use this loop and fill the worksheet as you go:

1. Happy path with A; note every request and state transition.
2. Repeat with B (other user/tenant) and low-privilege role; look for data leaks or mutation.
3. Mutate one trust boundary at a time: price/quantity/ID/role/status/flow/version/parser.
4. Check state and side effects after each mutation from both accounts.
5. Run concurrency/sequential comparison on one-shot or counter operations.
6. Save the minimal raw request/response pair, IDs, timestamps and observable before/after state.
7. Search disclosed reports/Hacktivity/issue trackers for the same endpoint/pattern; if duplicate,
   note it and move to a variant or chain.

### Example recipes

**E-commerce checkout:** price/quantity/cart mutation → negative or fractional flows → coupon
stacking/replay/race → shipping/tax/currency/client total → address/country/shipment changes after
payment → refund/cancel/fulfilment state abuse → inventory hold denial → order/IDOR of another
user's order/invoice.

**SaaS org/billing:** invite/accept/remove races → role change + stale sessions → seat count
after invite/remove → trial/plan downgrade/upgrade proration → SSO/domain join bypass → billing
email/owner change → export/audit log IDOR → API key scope and rotation → feature-gate bypass.

**Fintech/wallet:** negative/fee/rounding amounts → transfer-to-self/other tenant → withdraw
after balance lock or concurrent withdrawal → refund/chargeback after credit → idempotency key
replay → KYC tier bypass → webhook/payment callback replay → statement/export IDOR.

**Booking/marketplace:** double-book same slot via race → hold without payment → price change
between quote and confirm → cancel/refund after service → provider vs customer role actions →
payout/ledger mismatch → booking details/IDOR.

**API/GraphQL:** mass assignment on input objects → aliases/batch bypass of rate limits/authz →
field-level authz and excessive data → introspection/schema leaks → old API version behavior →
PATCH/PUT/DELETE method swaps → pagination/filter/export leaks.

## Phase 5 — Validate impact and eliminate false positives

Before reporting, answer all of these:

- Is the behavior reproducible from a fresh session with a minimal number of steps?
- Does it persist server-side (DB/ledger/email/audit), not merely in the browser UI?
- Could it be intended? Check docs, pricing, help center, comments, feature flags.
- What is the worst concrete impact with the minimum proof? (financial loss, unauthorized data,
  privilege escalation, cross-tenant access, resource exhaustion, compliance exposure)
- Is it out of scope, a known issue, duplicate, or requiring privileged preconditions disallowed
  by the program? Search disclosed reports and program changelog.
- Did you avoid real user data, side effects and real funds beyond allowed test accounts? Redact
  secrets in evidence and clean up created records where possible.

False-positive patterns that waste triage time: client-side validation not reflected server-side;
cache/browser-only state; stale UI after server rejected request; self-XSS; "IDOR" where the user
is authorized; missing headers/rate limits without demonstrated impact; scanner output using a
payload that never reached the business rule; duplicate reports for the same root cause.

## Phase 6 — Report for triage and payout

Use `templates/bug-bounty/report.md`. Keep it short and evidence-first:

- Title formula: `[bug class] in [feature] allows [actor] to [impact]` (e.g., "Race condition in
  coupon redemption allows unlimited discount on one order").
- Summary: 3–5 lines including asset, role, bug, and impact.
- Steps: numbered, minimal, with exact request/response snippets and markers (`A`, `B`, tenant
  IDs). Show the before and after state and duplicate effect.
- Expected vs actual, root cause (server derivation/atomicity/state/authz), business impact,
  remediation, references (WSTG/OWASP), CVSS 3.1 or 4.0 if the program uses it.
- Attach raw evidence or a HAR/JSONL file; do not paste session cookies/tokens; do not include
  unrelated user data.
- Avoid AI-sounding filler and unproven severity claims; HackerOne's 2026 triage shift penalises
  vague, unverified reports. One clear, reproducible finding beats ten speculative ones.

## Tooling map (verified on this host)

| Need | Tool / path |
|---|---|
| Intercept/capture requests | `mitmproxy` 12.3.2 (installed), browser devtools, `curl -i` |
| Actor session capture (HAR 1.2 / Burp XML / raw HTTP) | `tools/web/session-ingest.py` (stdlib Python) |
| Raw HTTP request capture | Burp/Caido or write request file; `race-tester.py` parses HTTP/1.1 raw request |
| Invariant, matrix, baseline/burst race harness | `tools/web/logic-harness.py`; spec template `templates/bug-bounty/logic-harness-spec.json` |
| Race burst (HTTP/1.1 last-byte sync / HTTP/2 single-write) | `tools/web/race-tester.py` (`h2` 4.4.1 installed) |
| Local known-flaw benchmark | `lab/business-logic/benchmark.py` (+ `app.py`, `spec.json`; intentionally vulnerable, loopback only) |
| Parallel API probing/OpenAPI | `schemathesis` 4.36.5, `newman` 6.2.3, `ffuf` |
| Parameter discovery | `arjun`, `ffuf`, `wordlists/business-logic/field-names.txt` |
| Numeric/type fuzzing | `ffuf` with `wordlists/business-logic/values.txt` (per parameter/field) |
| Recon | `httpx` (ProjectDiscovery), `katana`, `gau`, `waybackurls`, `nuclei` (surface/known CVEs only) |
| Mobile/JS evidence | `katana -jsl`, `mitmproxy`, `adb`/`frida`, `jadx`/`apktool`/REA |
| Domain research + vertical attack packs | `../../skills/artk-business-logic/references/business-domain-playbooks.md` |
| App-type packs (dating/social, live, messaging/UCaaS, SaaS/AI, enterprise/IoT/health) | `../../skills/artk-business-logic/references/app-type-playbooks.md` |
| HackerOne directory filters, 2026-12-28 snapshot, program mining | `../../skills/artk-business-logic/references/hackerone-program-research.md` |
| Flow/invariant coverage tracker | `templates/bug-bounty/business-coverage.json` → `workflow/business-coverage.json` |
| Worksheet/report | `templates/bug-bounty/business-logic-worksheet.md`, `templates/bug-bounty/report.md` |

Notes: `race-tester.py` is a burst sender and `logic-harness.py` evaluates declared invariants;
neither is a proof engine. `session-ingest.py` output contains live secrets. `race-tester.py`
supports `--insecure` for test certificates and rejects HTTP/2 requests with `Transfer-Encoding`
(capture a non-chunked request). The bundled business-logic lab was benchmarked locally only
(9/9 known flaws detected, 0 false positives on the safe control, including multi-request
refund/cancel and transfer races); remote labs such as
PortSwigger Web Security Academy, OWASP Juice Shop and WebGoat were not run.

Docker-backed tools need Docker Desktop running (see `CAPABILITIES.md`). Burp/Turbo Intruder are
not installed; use them as external manual tools if available (Turbo Intruder gated requests and
`Engine.BURP2` with `concurrentConnections=1` for HTTP/2 single-packet attacks are the reference
implementation for gated/multi-endpoint races).

## Sources

Accessed 2026-12-28:

- PortSwigger Web Security Academy, *Business logic vulnerabilities* —
  <https://portswigger.net/web-security/logic-flaws>; *Examples* —
  <https://portswigger.net/web-security/logic-flaws/examples>.
- PortSwigger Web Security Academy, *Race conditions* —
  <https://portswigger.net/web-security/race-conditions>; whitepaper *Smashing the state machine:
  the true potential of web race conditions* — <https://portswigger.net/research/smashing-the-state-machine>.
- PortSwigger, *Turbo Intruder* (gated requests / BURP2 single-packet mode) —
  <https://github.com/PortSwigger/turbo-intruder> and `docs/race-conditions.md`.
- OWASP Web Security Testing Guide, *14. Business Logic* (WSTG-BUSL-01..11) —
  <https://wstg.owasp.org/latest/14-Business_Logic/>.
- OWASP Cheat Sheet Series, *Business Logic Security* —
  <https://cheatsheetseries.owasp.org/cheatsheets/Business_Logic_Security_Cheat_Sheet.html>.
- OWASP, *API Security Top 10 2023* — <https://owasp.org/API-Security/editions/2023/en/0x11-t10/>.
- HackerOne, *Navigating the AI Wave: How We're Keeping Security Research Meaningful* (November
  24, 2026) — <https://www.hackerone.com/blog/ai-driven-report-volume-insights-and-actions>.
- HackerOne, *Hacker-Powered Security Report 2025/26* (business logic as premium battleground) —
  <https://www.hackerone.com/report/hacker-powered-security>.
