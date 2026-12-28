# HackerOne Program Research and App-Type Selection

Use this reference to turn the public HackerOne directory into a target-specific business model
before testing. **Snapshot date: 2026-12-28.** Program visibility, scope, policy, bounties,
invitation status and rules change; re-query the live page before relying on any row here.
This file records the landscape used to choose and extend the playbooks, not an authorization or
a guarantee that a program is accepting reports.

## 1. What the public directory exposes

HackerOne's Help Center describes the Directory as a community-curated list of program contacts
and policies. Its documented filters are **program features** (IBB, offers bounties, high
response efficiency, managed by HackerOne, offers retesting, active program, bounty splitting)
and **asset type**, not an official industry taxonomy. HackerOne pages and directory links
observed on 2026-12-28 use filters such as:

- `offers_bounties=true`, `active=true` / `active_program=true`, `managed=true`,
  `high_response_efficiency=true`, `page=1`;
- `asset_type=URL`, `asset_type=CIDR`, `asset_type=GOOGLE_PLAY_APP_ID` (use the live filter UI
  for other asset-type values; mobile app stores are first-class assets);
- `order_field=resolved_report_count`, `order_field=launched_at`, with `order_direction=DESC`
  (other sort fields shown in the live UI).

Example public directory URLs fetched for this snapshot:

- <https://hackerone.com/directory/programs?offers_bounties=true&order_field=resolved_report_count&order_direction=DESC>
- <https://hackerone.com/directory/programs?offers_bounties=true&order_field=launched_at&order_direction=DESC>
- <https://hackerone.com/directory/programs?offers_bounties=true>

The directory is heavily client-rendered. When fetching it through a text-rendering proxy, a
query string may return the default list; keyword queries such as `query=dating` or
`search=dating` returned unfiltered/generic rows, so verify filters in a browser/rendered view
or by opening individual program pages and classify app types manually. HackerOne program pages
and policies are the source of truth for scope, not the directory table.

## 2. Landscape snapshot (2026-12-28)

Examples below were observed in the public directory's top-resolved and recently-launched
`offers_bounties=true` views or on the linked program pages. **This is not an exhaustive list and
is not a statement of current scope, bounty, active status or invitation status.**

| App category | Examples observed | Primary playbooks |
|---|---|---|
| E-commerce, retail and marketplaces | Coupang, Amazon VRP, Shopify, Mercado Libre, Whatnot, Meesho, Starbucks, Abercrombie & Fitch | Domain 2.1/2.2 |
| Dating and social discovery | Tinder, Bumble, Match Group page (Match.com, Meetic, POF, OkCupid brands), POF, Meetic | App-type 1 + Domain 2.7 |
| Social, content, live and adult | TikTok, Stripchat, Chaturbate, Live Nation | App-type 2 + Domain 2.5/2.7 |
| Media, streaming and music | Netflix, Spotify, Vimeo | App-type 2 |
| Travel, booking, aviation and hospitality | Airbnb, Booking.com, Agoda, Live Nation | Domain 2.5 |
| Food delivery, logistics and local commerce | DoorDash, Wolt, Coupang | Domain 2.6 |
| Fintech, payments and crypto | PayPal, Coinbase, Robinhood, Coinmate, Clear, Banco Plata, 1win | Domain 2.4/2.9 |
| Telecom, messaging and UCaaS | AT&T, Twilio, 8x8 | App-type 3 |
| SaaS, developer platforms, cloud and productivity | GitHub, GitLab, Vercel, Notion, Acronis, UiPath | Domain 2.3 + App-type 4 |
| AI platforms | Anthropic | Domain 2.8 |
| Gaming | Epic Games, Valve | Domain 2.7 |
| Consumer hardware, IoT, enterprise device ecosystems | Logitech, Xiaomi | App-type 5 |

For comparison, the top-resolved view (ordered by `resolved_report_count`) also included Amazon
VRP, Shopify, PayPal, GitLab, GitHub, Starbucks, Mercado Libre, SpaceX, UiPath, Spotify, Vimeo,
Airbnb, TikTok, Valve, Booking.com, Acronis, 8x8, Logitech, Xiaomi and Coinbase. The
recently-launched view (ordered by `launched_at`) included Coupang, Live Nation, Vercel, Common
Codes (dEU wallet), Arc, Wolt, Abercrombie & Fitch, Agoda, Anthropic, Coinmate, 1win, Whatnot,
Clear, Meesho, Twilio, Banco Plata, Notion, Stripchat, DoorDash and Robinhood. Use these lists
to pick a category to study, then read the live program page. The snapshot did not verify a
dedicated government/risk/insurance program; query the live directory and apply Domain 2.9 and
App-type 5 when one appears. HackerOne also lists VDP-style programs and other categories not
mapped in this snapshot.

## 3. Dating and social-discovery research notes

Dating programs are a small but explicit HackerOne category and are privacy/consent-sensitive
rather than purely transactional. Key public-page facts fetched on 2026-12-28:

- **Tinder** — <https://hackerone.com/tinder> (bounty program). The fetched policy's **Areas of
  Interest** emphasize user privacy/data security: non-public sensitive user data exposed,
  account takeover, editing another user's data, **forcing a match with a user**, and **precise
  user location exposure**. It explicitly says premium-feature or paywall bypasses are lower
  priority relative to findings exposing or compromising user data. The policy excludes (among
  others) automated-tool reports, social engineering, mass account creation, most GPS spoofing
  and theoretical issues. The fetched policy also requires an `X-HackerOne: <username>` header
  on testing traffic, registration with an `@wearehackerone.com` email, no destructive automated
  testing and no public disclosure without consent.
- **Match Group** — <https://hackerone.com/match>. HackerOne's public Match Group page (indexed
  content on 2026-12-28) lists Match.com, Meetic, Plenty of Fish (POF) and OkCupid as brands;
  separate pages exist for **Meetic** (<https://hackerone.com/meetic>) and **POF**
  (<https://hackerone.com/pof>).
- **Plenty of Fish** — <https://hackerone.com/pof>. The fetched policy says participation is
  **invitation-only**, scope includes `*.pof.com` and listed App Store/Google Play/Windows mobile
  apps, and **automated testing is not allowed**. Confirm invitation status, scope and the latest
  policy before touching the target.
- **Bumble** — <https://hackerone.com/bumble>. Public HackerOne program page; search results
  confirmed the page and policy/scope exist, but the fetched page was dynamically rendered.
  Read the live policy and scopes for scope, automation and eligibility rules.
- **Chaturbate** and **Stripchat** — adult/live platforms present in public program results;
  treat as media/live + adult privacy (performer data, private shows, tips/payouts), not just
  mainstream dating.

The practical lesson for the toolkit: a dating app needs the **App-type 1** flow and invariant
pack (matching consent, location/proximity privacy, private media, block/unmatch/deactivation,
verification/moderation, premium entitlements), not only the generic e-commerce/SaaS packs.
Most programs reject speculative location-spoofing and automated-scan reports; the high-value
questions are whether a real client can read another user's private data, force a match, access
private media, escape block/unmatch/deletion, or manipulate verification/premium state.

## 4. Program page mining checklist

For every candidate program, open its live page and record the following in `business/model.md`
under a `## Program and policy context` section, and in the worksheet header:

| Field | What to capture |
|---|---|
| Program URL / type | `https://hackerone.com/<handle>`, public bounty vs VDP, managed, invitation-only/private, retesting/collaboration |
| Policy and version | Policy URL, fetched date, last-updated date/version and `policy_versions` changes if present |
| Scope | `policy_scopes`: domains, APIs, mobile apps/store IDs, binaries, CIDRs, source repos, out-of-scope assets |
| Rules | Rate limits, account creation rules, automation/scanner rules, social-engineering limits, data-handling/disclosure, age/region requirements |
| Exclusions / signal | Core ineligible findings, excluded classes, response/signal requirements, duplicate policy |
| Payout/priority signals | At least minimum/average/top reward bands and explicitly lower-priority areas; use as prioritization, not a guarantee |
| Prior art | Hacktivity, thanks, disclosed reports and policy changelog for duplicate checks and accepted-impact language |
| Access dependencies | Test-account eligibility, app-store region, verification/phone/KYC, external providers, required headers/cookies |
| Classification | Business model + app type + selected domain/app-type packs + critical flows to model |

Then use the research protocol in `business-domain-playbooks.md`:

1. **Inventory candidate programs** with directory filters, live page contents and a category
   hypothesis. Record programs you skip and why (no invitation, out of scope, insufficient
   access, duplicate saturation, non-business asset).
2. **Map each program to one primary domain pack and one app-type pack**, plus secondary packs
   for any cross-cutting flow (payments, identity, media, AI, telephony).
3. **Write critical flows and dishonest-user hypotheses before endpoint testing**; use Hacktivity
   and disclosed reports to avoid duplicates and learn the program's accepted severity language,
   not as a substitute for your own invariant tests.
4. **Translate policy rules into test constraints** in the engagement workspace: allowed account
   count, automation limits, forbidden data access, required headers and cleanup.
5. **Update the packs when a new category appears.** If a public program does not fit the current
   table, add its product type and critical objects to this file or the domain/app-type playbook
   and note the source/date.

## 5. Practical selection cues

- **Highest logic/value density for training:** fintech/wallet/ledger, e-commerce/marketplace,
  SaaS entitlements, travel/booking, food delivery/logistics, dating/social privacy, media
  paywalls and developer/AI credits. Each has conserved resources, multi-actor workflows or
  privacy state that can be verified server-side.
- **Programs with strong privacy/integrity language** (e.g., dating, social, health, finance)
  usually reward authorization/IDOR, account takeover and data exposure more than low-impact
  paywall bypasses. Read the program's own priority language first.
- **Unknown or new categories** — build the model from the product's onboarding, pricing/help
  pages, API schema and test accounts; do not force a dating/social app into an e-commerce
  worksheet.

## 6. Sources

- HackerOne Directory: <https://hackerone.com/directory/programs> and Help Center *Directory*:
  <https://docs.hackerone.com/en/articles/8410373-directory> (fetched 2026-12-28).
- Dating programs: <https://hackerone.com/tinder>, <https://hackerone.com/bumble>,
  <https://hackerone.com/match>, <https://hackerone.com/pof>, <https://hackerone.com/meetic>.
- App-type test surfaces: [app-type-playbooks.md](app-type-playbooks.md); business flows:
  [business-domain-playbooks.md](business-domain-playbooks.md).
