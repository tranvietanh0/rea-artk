# Business Domain Playbooks

Load this reference before Phase 1 of `artk-business-logic`, or whenever the target's business
model becomes clearer. It adds **business-domain research** and **vertical-specific attack
thinking** on top of the generic test families in `methodology/business-logic.md`.

These playbooks are research lenses, not auto-exploit claims. The target's own docs, UI, API,
mobile clients, state, and policies determine what is valid. Every critical flow selected here
still needs explicit invariants, adversarial tests, server-state verification, and a coverage row
in `workflow/business-coverage.json`.

## 1. Business-first research protocol

Do not start from parameter fuzzing. Start from how the product makes money, moves value, grants
authority, and completes a transaction for a real user.

### 1.1 Build the business model

Answer these before selecting payloads:

| Question | What it gives you |
|---|---|
| What does the product sell, and to whom? | Business model: B2C shop, B2B SaaS, marketplace, fintech, booking, ads, etc. |
| Who pays whom, when, and how much? | Money flows, checkout/payment steps, commissions, fees, payouts, refunds, credits |
| What is the unit of value? | Order, subscription, seat, booking slot, wallet balance, credit, API call, content, entitlement |
| Where is the source of truth? | Server DB, payment provider, ledger, inventory service, entitlement cache, identity provider, webhook state |
| Which actors and tenants exist? | Anonymous, customer, member, owner, admin, support, seller, provider, API key, OAuth app |
| What must always be true? | Invariants for price, ownership, state transitions, quotas, concurrency, entitlements, retention |
| Which flows move the most value or authority? | Test priority: money/authority first, cosmetic features last |
| What integrations are involved? | Payment gateway, KYC provider, email, shipping, SSO/SCIM, webhooks, object storage, AI/tool APIs |

Write the result to `business/model.md` and initialize `workflow/business-coverage.json` from
`redteam-toolkit/templates/bug-bounty/business-coverage.json`.

### 1.2 Mine business sources

Collect evidence from the target and public sources, and compare what the business promises with
what the backend enforces:

| Source | What to extract |
|---|---|
| Landing, pricing, plans, feature matrix | Plans, limits, trials, seats, credits, overage, billed units |
| Help center, FAQ, onboarding emails | Expected happy path, cancellation/return/refund policies, eligibility rules |
| Terms, acceptable-use, refund/return/cancellation/shipping policies | Business rules and edge cases that should be server-enforced |
| API docs, OpenAPI, GraphQL schema, SDKs | Parameters, enums, object relationships, bulk/export/legacy endpoints, hidden fields |
| JS bundles, source maps, mobile app, old clients | Extra fields, feature flags, unpublished endpoints, old flows with weaker validation |
| Changelog, status page, release notes | Newly launched/renamed flows, migrations, deprecations, async jobs and incident workarounds |
| Public bug bounty reports/Hacktivity, issue trackers | Previously found variants; avoid duplicates and pivot to a distinct bypass/chain |
| Admin/support/ops surfaces | Privileged actions, impersonation, manual overrides, refund/credit tools, exports |

Treat docs as hypotheses: features can be gated, region-specific, stale, or enforced differently
on web, mobile, and old API versions. A mismatch between the published rule and the live API is
often the seed of a finding.

### 1.3 Observe every real flow

Use test accounts and record the happy path before mutating anything:

1. Enumerate entry points: web, mobile, legacy API versions, GraphQL, admin/support, email links,
   webhooks, imports/exports, CLI/SDK.
2. Trace each **value flow** end-to-end: trigger → request chain → server state change → external
   integration → notification/ledger → completion or reversal.
3. Draw a state machine per object (including failure, cancel, expire, retry, dispute, revoke).
4. Note synchronous versus asynchronous steps, timers, webhook ordering, idempotency keys and
   eventual-consistency windows.
5. Capture which values are server-returned, which are user-supplied, and which are recomputed.

A flow is only modeled when you can state who acts, on which object, from which state, what
changes server-side, and which invariant could be broken.

### 1.4 Convert research into tests

For every critical flow, write in the worksheet and `business-coverage.json`:

- **Flow and business value** — e.g. "checkout turns a cart into a captured payment and order".
- **Actors and tenants** — including attackers and privileged/support roles.
- **Objects and identifiers** — owner/tenant links and the server-side source of truth.
- **States and transitions** — valid and exceptional edges.
- **Invariants** — each statement must be falsifiable and tied to observable state.
- **Dishonest-user hypotheses** — get value free, double-dip, avoid payment, escalate authority,
  retain access after revocation, read another tenant, deny inventory, launder credit, extract data.
- **Priority** — `critical` (money, account takeover, tenant isolation, scarce inventory),
  `high` (entitlement/role/abuse), `medium` (limited impact), `low` (cosmetic).

Use six invariant families as a checklist:

1. **Value/payment** — price, tax, currency, discount, fee, refund, balance, payout, settlement.
2. **Entitlement/authority** — plan, seat, role, permission, quota, approval, KYC tier.
3. **Ownership/tenant** — actor owns or is authorized for this object/resource.
4. **Lifecycle/time** — valid state transitions, expiry, cancellation, revocation, retries.
5. **Concurrency/idempotency** — one-shot effects happen once; conservation holds under races.
6. **Privacy/compliance** — retention, deletion, export, audit, data minimization.

### 1.5 Domain research questions

- Who is the **buyer**, who is the **payer**, and who is the **beneficiary**? Can those identities
  be separated or confused?
- Where does **credit** enter the system before real money settles (trial, promo, wallet, escrow,
  payout ledger)? Can it be withdrawn, transferred, refunded, or spent twice?
- What can be **queued, retried, cancelled, reversed or disputed**? Those transitions are where
  state and concurrency bugs live.
- Which values are **shown to the client and accepted back**? Treat price, total, tax, shipping,
  role, owner, plan, status, limit, timestamp, fee, currency and credit as suspect until proven
  server-derived.
- Which flows can be performed by **two actors** or **two clients** at once (buyer/seller,
  owner/member, admin/support, web/mobile, live/test mode)?
- What would a **support agent** do to fix a customer problem? The same adjustment, override, or
  impersonation primitive may be reachable with a normal token by mistake.

## 2. Domain packs

Select every matching pack. Most real products combine several (for example, a SaaS marketplace
with subscriptions and payouts).

### 2.1 E-commerce and retail

**Business flow:**
`catalog → cart → promo/shipping/tax quote → checkout → payment authorize/capture → order →
fulfill/ship → deliver → return/exchange → refund → reconciliation`.

**Value objects and ledgers:** cart, line item, SKU/variant, price list, coupon, gift card, store
credit, order, payment intent/charge, refund, return/RMA, shipment, invoice, loyalty/referral
credit, inventory reservation.

**Invariants to write before testing:**
- Charged amount equals server-derived item price + tax + shipping − valid discounts in one currency.
- Discounts respect eligibility, caps, product/region scope, per-user/order/global usage and stacking rules.
- Captured amount ≤ authorized; refunds ≤ captured minus previous refunds; refunds use the allowed tender.
- Inventory reservations are tied to an order/payment and expire/release; scarce stock cannot oversell.
- Post-payment changes to items, price, address, currency, or tax re-derive the total or are blocked.
- Coupon/gift-card/store-credit/referral value cannot be minted, reused, transferred, or cashed out outside policy.
- Order/return/refund state transitions are ordered; customers and sellers see only their objects.
- Payment/fulfilment webhooks are authenticated, replay-safe and idempotent.

**High-yield attack ideas:**
1. **Price/quote tampering:** mutate `price`, `unit_price`, `total`, `subtotal`, `tax`, `shipping`,
   `currency`, `quantity`, discounts or lines; try negative/fractional/huge values, duplicate keys,
   alternate content types, old API/mobile versions, and quote-then-pay drift. Confirm the actual
   charge/order ledger, not just the response.
2. **Discount arbitrage:** coupon stacking, replay, case/whitespace/code variants, expired or
   other-product/region coupons, add/remove item after discount, cart split/merge, multiple
   accounts, buy-one-get-one manipulation, gift card + cash refund mix, store credit purchase.
3. **Payment lifecycle:** pay → cancel → refund → chargeback paths; partial/multiple captures;
   reusing a payment intent or order ID for another cart/account; zero/negative amount capture;
   capture after cancel; refund before capture; cross-currency mismatch; webhook replay or amount
   tampering.
4. **Fulfilment/returns:** refund without return when required; return more than bought; refund
   from another order; partial-refund rounding; change item/address/country after payment; cancel
   after shipment; refund twice via return + cancel; exchange price difference; shipping fee abuse.
5. **Inventory/abuse:** reserve stock without paying or extend holds; race the last item; hold
   multi-account promo/referral credits; abuse review/loyalty points; denial of stock to others.
6. **Seller/support cross-flow:** seller ID swap, platform-funded seller coupons, commission or
   refund allocation errors, admin price override, support impersonation/refund tools.

**Discovery signals:** checkout JS totals vs API totals, `/cart`, `/checkout`, `/payment`,
`/return`, `/refund`, `/reorder`, currency/country switchers, guest checkout linking, price
experiments, webhook endpoints, admin/support actions, mobile checkout, old API versions.

### 2.2 Marketplace and multi-vendor platforms

**Business flow:**
`seller onboarding/KYC → listing → buyer order → platform holds funds → fulfilment → acceptance
→ commission/fee → seller payout/escrow release → dispute/refund/adjustment`.

**Value objects and ledgers:** seller account, listing, order item, platform commission, escrow,
payout, fee, dispute, coupon funding split, review, rating, seller bank account, message/thread.

**Invariants:**
- Orders, payouts and disputes are scoped to the correct seller and buyer; no cross-seller reads/mutations.
- Escrow/ledger is conserved: buyer payment − refunds = seller payout + platform fees (per policy).
- Payout only for eligible, completed, non-refunded, non-disputed orders; commission/fee is server-derived.
- Seller cannot fund discounts from the platform, pay themselves, or bypass KYC/tier limits.
- Reviews/ratings require a qualifying transaction and cannot be self-generated or bulk-manipulated.
- Payout account changes require re-authentication/verification; pending payouts follow the verified account.

**High-yield attack ideas:** seller A token on seller B product/order; price/commission/shipping
funding split tampering; payout race or payout after refund/dispute/cancel; payout bank-account
change race; self-buy/self-referral with two accounts; coupon split manipulation; refund before
payout vs payout before refund; platform fee negative/fractional; listing/message/order IDOR;
review without purchase; seller contact/address leak via API/GraphQL; KYC/KYB bypass; dispute
reopen after resolution.

### 2.3 SaaS, B2B and subscription products

**Business flow:**
`signup → verify → create org/workspace → invite/join → assign role → trial/subscribe → use
seats/usage/credits → upgrade/downgrade/renew → invoice/payment → cancel/dunning → export/offboard`.

**Value objects and ledgers:** user, org/tenant/workspace/project, membership, role, invitation,
seat, plan, subscription, invoice, payment, credit, usage meter, API key, SSO/SCIM connection,
webhook, audit log, export, shared link.

**Invariants:**
- Authorization is scoped to the organization/workspace/project/resource, not just the session.
- Role removal/revocation invalidates effective access for old sessions, tokens, API keys, invites, shared links.
- Seat and usage invoices match active members and metered events; proration is server-derived.
- Plan entitlements match subscription state; downgrade removes paid features; trial cannot be farmed.
- Invites are bound to the intended org/email and fail after expiry/revocation; accepting cannot switch tenant.
- SSO domain ownership and SCIM provisioning/deprovisioning are enforced; domain join cannot self-assign privileged roles.
- Usage events are authenticated, deduplicated and attributed once to the correct tenant/plan.

**High-yield attack ideas:** invite/accept/remove race and seat overflow; role change with stale
session/token; mass-assignment of role/owner/plan/seat/credit; trial restart via alias, new org,
or email/domain reuse; proration loops (upgrade → downgrade → refund); feature gate kept after
downgrade/cancel; cross-tenant project/file/export/audit IDOR; shared-link scope; API key scope
or rotation residual access; SSO domain claim and email-linking; SCIM deprovision bypass; billing
email/owner takeover; usage-meter replay or client-supplied quantity; invoice/credit tamper.

### 2.4 Fintech, wallets, payments and lending

**Business flow:**
`KYC/onboarding → deposit/fund → available/pending balance → transfer/pay → fee/interest/FX →
withdraw → refund/chargeback → statement/dispute → account closure`.

**Value objects and ledgers:** account, balance (available/pending/locked), double-entry ledger,
transaction, payment order, refund, chargeback, fee, FX quote, withdrawal, bank account, card,
limit/KYC tier, idempotency key, webhook, statement.

**Invariants:**
- Ledger conservation: every movement has matching debit/credit entries in the same currency.
- No negative balance; transfers/withdrawals ≤ available balance including holds; pending funds are not spendable.
- Fees, interest, FX rates and limits are server-derived and tier/currency consistent.
- A refund reverses the original funding up to captured minus prior reversals; a chargeback adjusts the ledger.
- Idempotency keys are scoped, stable and return the same result on retry.
- Withdrawal destination changes require verification; payouts cannot race a destination change.
- KYC/limit tiers cannot be self-assigned; aliases, currencies, cards or linked accounts cannot bypass limits.

**High-yield attack ideas:** negative/zero/fractional/rounding amounts and tiny-value loops; FX or
currency mismatch; transfer-to-self/other tenant; concurrent withdraw/transfer/refund; withdrawal
after balance lock; refund after external withdrawal; spending pending credit; PSP webhook replay,
unsigned callback, amount/order swap; KYC field/old-API bypass; limit bypass across subaccounts,
cards or currencies; idempotency-key collision across actors/endpoints; bank-account change race;
statement/ledger IDOR; fee/cashback loops.

### 2.5 Booking, travel, events and reservations

**Business flow:**
`search → availability/quote → hold/deposit → pay/confirm → modify/cancel → voucher/refund →
check-in/consume → review/settlement → host payout`.

**Value objects and ledgers:** listing/venue, slot/seat/room/unit, calendar, quote, hold, booking,
payment, deposit, cancellation policy, voucher/credit, check-in, review, host payout.

**Invariants:**
- Capacity is atomic: a slot/seat/room is never confirmed twice beyond inventory.
- Price, dates, guests, taxes and fees are locked to the valid quote/hold; modification re-derives all of them.
- Holds expire or convert to paid; expired/cancelled holds release inventory.
- Cancellation/refund/voucher rules follow policy and never exceed paid value minus consumed service.
- Check-in/consumption only for a valid paid booking at the correct time/place; reviews require completed stay.
- Host/guest/provider roles cannot access or mutate each other's bookings, calendars, prices or payouts.

**High-yield attack ideas:** race two bookings on one slot; hold without payment or extend via
edit; price change between quote and pay; dates/guests/rate plan changes; cancel after check-in;
refund after service consumed; voucher + cash refund double-dip; modify premium then downgrade;
cross-guest booking IDOR; host calendar/price/availability tamper; review without stay; payout
before check-in; timezone/date-boundary and currency/locale abuse; first-booking promo with
cancel/rebook loop.

### 2.6 Logistics, delivery and ride-hailing

**Business flow:**
`request → match/provider acceptance → pickup/transit → delivery/trip completion → fare/commission
→ payout → cancellation/return/refund/dispute`.

**Value objects and ledgers:** shipment/trip, rider/driver/courier, route, fare/quote, surge,
promo, COD payment, commission, payout, proof of delivery, address/contact, wallet.

**Invariants:**
- Fare/distance/surge/commission come from trusted trip or route data, not client-reported values.
- Trip status transitions are ordered; only the assigned driver/rider can progress their trip.
- COD collected matches order amount and is remitted; payout/commission totals conserve funds.
- Promo/referral eligibility is server-side and not self-farmed; cancellation-fee rules apply.
- Location/contact data is exposed only to the eligible party during the active task.

**High-yield attack ideas:** spoofed GPS/route/distance/fare; skip status to completed; concurrent
accept/cancel/driver reassignment; multiple active trips; self-match/referral farming; payout race
or payout after refund; promo stacking; COD not remitted; trip/address/phone IDOR; post-trip
location leak; linked-account or device-session abuse; cancellation-fee bypass; test/live-mode mix.

### 2.7 Social, creator and gaming economies

**Business flow:**
`account → content/community → engagement → monetization (subscription, gift, ad, marketplace) →
earnings/payout`; virtual economy: `buy/earn currency → spend/trade/redeem → refund/chargeback →
withdraw/payout`.

**Value objects and ledgers:** account/profile, content, subscription, gift, tip, creator earnings,
payout, virtual currency, item/entitlement, trade/escrow, inventory, moderation role, report,
vote/follow, loot box/shop.

**Invariants:**
- Account/content entitlements and private visibility are enforced server-side for every client.
- Virtual currency and items are conserved except through authorized grants; purchases grant once.
- Refunds/chargebacks claw back granted currency/items or block spending; payouts use eligible earnings.
- Trades are atomic and ownership transfers exactly once; item duplication is impossible.
- Moderation/admin roles have scoped powers; votes, likes, reviews and engagement are non-forgeable.
- Game state, rewards, cooldowns and match results are server-authoritative, not client-declared.

**High-yield attack ideas:** purchase webhook replay or race; refund after spending; trade
duplication/concurrency; negative/fractional currency; self-gift/self-referral; paywall or private
content IDOR; creator payout after chargeback; moderator permission abuse; vote/like manipulation;
client-authoritative inventory/score; guest-account merge duplicating items; loot-box odds or
randomness tampering; gift-card code enumeration/replay.

**Dating/social-discovery add-on:** for matching consent, proximity/location privacy, private
media, verification/moderation, block/unmatch/deactivation and premium/consumable surfaces, load
[app-type-playbooks.md](app-type-playbooks.md) section 1.

### 2.8 AI, agent and API platforms

**Business flow:**
`signup → trial/credit → workspace/API key → model/tool call → usage metering → billing/plan →
export/delete`; agents: `instruction → context/RAG → plan → tool call → action → observation`.

**Value objects and ledgers:** workspace, API key, model/deployment, conversation, file/RAG
corpus, tool connection, credit/usage meter, plan/rate limit, agent action, webhook, audit log.

**Invariants:**
- Model, tool, credit, plan, rate limit and cost fields are server-controlled and metered once.
- Tenant/workspace isolation holds for conversations, retrievals, embeddings, files and tool credentials.
- Agent/tool calls respect the acting user's permissions and any required approval; prompts from
  content never bypass server-side authorization.
- Tool URLs/imports cannot reach internal services or exfiltrate secrets; outputs are untrusted.
- Data export/delete/retention follow tenant and role rules; audit events are immutable and scoped.

**High-yield attack ideas:** client-supplied model/tool/cost/credit/plan fields; negative/huge
token or usage counts; replay of completion/billing webhooks; credit/usage race; cross-tenant
conversation/file/RAG IDOR; prompt injection through files/emails/web pages into tool actions;
SSRF via tool URL; direct tool/API call bypassing agent approval; over-privileged agent credential;
old-client API; export/delete IDOR; hidden tool endpoints; tenant enumeration through vector search.

### 2.9 Other verticals — quick prompts

| Business model | Core flow | High-value invariants | High-yield tests |
|---|---|---|---|
| B2B procurement/approvals | Requisition → quote → approval → PO → invoice → payment | Approval chain, segregation of duties, vendor ownership, budget limits, PO/invoice match | Approve own request, skip approver, replay approval, vendor IDOR, budget/currency tamper, PO conversion |
| Insurance/claims | Policy → claim → evidence upload → assessment → payout → appeal | Coverage/eligibility, payout ≤ coverage, assessor conflict, state order, document access | Claim after lapse, duplicate payout, reassess after close, adjuster IDOR, evidence swap |
| Lending/credit | Application → KYC → underwriting → offer → disbursement → repay → collections | Identity/KYC, income/eligibility, offer immutability, idempotent disbursement, repayment allocation | Offer/rate tamper, duplicate disbursement, income proof replay, KYC bypass, repayment race |
| Healthcare/appointments | Profile → search/slot → booking → intake → visit → billing | Patient/record access, slot exclusivity, consent, billing/insurance eligibility | Cross-patient record IDOR, double booking, consent bypass, provider role abuse |
| Education/LMS | Enroll → pay/access → course → assessment → certificate | Enrollment/payment entitlement, grade integrity, instructor/student boundaries | Entitlement bypass, grade tamper, exam replay, cross-course access |
| Real estate/classifieds | Listing → inquiry/offer → deposit → contract → settlement | Listing ownership, offer validity, deposit/escrow, contact/privacy | Listing hijack, offer race, deposit-after-withdraw, contact enumeration |
| Crowdfunding/creator | Campaign → pledge → escrow → milestone → payout/refund | Pledge/payout conservation, escrow release rules, refund timing, campaign ownership | Refund after payout, self-pledge, milestone bypass, duplicate payout |
| Ads/affiliate | Campaign → budget → auction/impression → click → conversion → invoice/payout | Budget/spend conservation, billable event legitimacy, commission attribution | Click/impression replay, budget race, conversion spoof, commission self-referral |
| HR/payroll | Employee → onboarding → attendance → payroll → reimbursement | Approval chain, payment destination verification, role boundaries, audit | Self-approval, bank-data race, salary tamper, offboarding residual access |

## 3. Choosing and combining packs

1. Start with the **revenue/value model** (where money, credit, authority, inventory or sensitive data moves).
2. Pick the primary vertical pack plus every secondary pack that matches a visible flow.
3. Choose an **app-type pack** from [app-type-playbooks.md](app-type-playbooks.md) when the
   interaction model adds distinct surfaces: dating/social discovery, social/live/adult, messaging/
   realtime/UCaaS, media, developer/cloud/AI, or enterprise/IoT/health. Combine it with the
   business packs rather than replacing them.
4. Add cross-cutting families: workflow/state, authorization/tenant, concurrency/idempotency,
   parser/normalization, webhooks/integrations, exports/uploads, AI actions.
5. Rank flows by **business impact × reachability × novelty**. Do not dilute effort on low-value
   cosmetic features while a checkout/refund/payout/invite flow is unmodeled.
6. For each flow, write invariant tests first; use `session-ingest.py` + `logic-harness.py` for
   sequences, matrices, server-state assertions, and baseline-vs-burst races.

## 4. Coverage and evidence rules

- Allowed invariant statuses are `pending`, `pass`, `fail` and `blocked`; allowed flow
  `test_status` values are `pending`, `running`, `completed`, `partial`, `blocked` and
  `skipped`. At closure no critical flow or invariant may remain `pending`/`running`.
- A flow is `completed` only when every critical invariant is `pass` or `fail` and the workspace
  contains evidence (raw request/response or harness report) plus server-state before/after proof.
- A flow is `blocked` only after technical bypass attempts and a documented missing human input
  or environment dependency; `skipped` requires a concrete target-specific reason (for example,
  the asset is static and has no accounts, transactions, entitlements, or business state).
- `partial` is allowed for a flow with at least one observed invariant result and at least one
  invariant individually `blocked` with its own bypass evidence. It is not completion; no
  invariant in a closed flow may remain merely `pending`.
- Generic parameter fuzzing, scanner output, or "tested one endpoint" does not close a business
  flow. Record which invariant each request falsified, and confirm persisted server-side state
  from the relevant actor(s).
- Every confirmed finding links to a flow ID and invariant ID in `business-coverage.json`; update
  the row when a finding is discarded as intended behavior or duplicate.
- Keep real funds, real user data and destructive actions out of tests unless the engagement's
  authorized objective requires impact proof; prefer test accounts/credits and verify reversibility.

## 5. Research basis

This reference distills the business-logic workflow already documented in:

- PortSwigger Web Security Academy, *Business logic vulnerabilities* and *Race conditions* —
  <https://portswigger.net/web-security/logic-flaws> and
  <https://portswigger.net/web-security/race-conditions>.
- OWASP WSTG, *14. Business Logic* (WSTG-BUSL-01..11) —
  <https://wstg.owasp.org/latest/14-Business_Logic/>.
- OWASP Cheat Sheet Series, *Business Logic Security* —
  <https://cheatsheetseries.owasp.org/cheatsheets/Business_Logic_Security_Cheat_Sheet.html>.
- OWASP API Security Top 10 2023 — <https://owasp.org/API-Security/editions/2023/en/0x11-t10/>.
- The toolkit's `methodology/business-logic.md` and `methodology/bug-bounty.md` (including
  HackerOne 2025/2026 report quality and triage context).

The vertical pack details are attack-surface hypotheses derived from those sources and common
multi-step workflow patterns; verify every rule against the target's own product behavior and
policies before reporting.
