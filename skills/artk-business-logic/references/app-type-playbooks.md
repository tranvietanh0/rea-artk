# App-Type Security Playbooks

Use this reference with [business-domain-playbooks.md](business-domain-playbooks.md). The domain
pack explains the business model, money/authority flow and domain invariants; an app-type pack
explains the interaction model and app-specific attack surface. Load both when the target fits
two rows.

HackerOne program examples below are discovery clues from the public directory snapshot in
[hackerone-program-research.md](hackerone-program-research.md) (2026-12-28), not a claim that a
program is still public, in scope, or accepting a given technique. Confirm current program scope,
policy version, automation rules and exclusions before testing.

| App type | Typical core flows / sensitive objects | Priority surfaces | Combine with |
|---|---|---|---|
| Dating and social discovery | preferences → discovery → match → chat → date; verification; premium/boosts | proximity/location privacy, match consent, private media, profile field authz, block/unmatch, entitlement, ATO | Domain 2.7 + this |
| Social, community, creator, live and adult | profile → post/live → feed → DM → subscription/gift → payout | private-content IDOR, media/CDN, live-room roles, gift/coin race, payout after chargeback, moderation authz | Domain 2.7 + this |
| Messaging, realtime and UCaaS | contact → conversation → message/call/file → history/export | WebSocket auth, conversation membership, media tokens, tenant isolation, recordings, push previews, contact discovery | Domain 2.3/2.8 + this |
| Media and streaming | browse → membership/paywall → stream/download → creator payout | signed URL/DRM, paywall/geo/age checks, private streams, performer privacy, tips/gifts, refunds | Domain 2.7 + this |
| Travel, booking and aviation | search → quote → hold → pay → change/cancel → refund/loyalty | fare rules, hold/overbooking, cancellation/refund, loyalty points, PII, partner APIs | Domain 2.5 |
| Food delivery, local services and logistics | cart → promo → pay → dispatch → deliver → refund/tip → courier payout | delivery radius, promo/refund, live courier tracking, tips/payout, merchant authz | Domain 2.6 |
| Fintech, crypto and insurance | onboarding/KYC → wallet/account → trade/transfer/withdraw → claim/loan | KYC tier, ledger/race, webhooks, chain replay, region/sanctions, trading controls | Domain 2.4/2.9 |
| SaaS, developer platforms, cloud and AI | org → project → invite/API key → usage → billing → deploy/RAG/tool | tenant isolation, PAT/CI/webhooks, seat/quota, credits/paywall, agent/tool authz, SSRF | Domain 2.3/2.8 + this |
| Telecom, enterprise, industrial, IoT and health | subscriber/patient → device/SIM → plan → support → telemetry/record | SIM/eSIM/port-out, device binding, remote support, telemetry, regulated records, partner APIs | Domain 2.3/2.4/2.9 + this |
| Government/civic | identity → service/application → document → payment → decision | account linking, document/PII, eligibility, reviewer authz, audit | Domain 2.9 |
| Gaming | account → match → economy → moderation | server-authoritative state, trades, loot/rewards, bans, cheating surfaces | Domain 2.7 |
| Static source, binary or CTF artifact | no live app flow | do not invent accounts/transactions; use the relevant RE/CTF workflow | Master note in `business/model.md` |

## 1. Dating and social discovery apps

These products combine a social graph, private media, precise location and a trust-and-safety
workflow. A small logic error can expose where a person is, who they liked, private photos or
messages, or let one user force a match — which is why dating programs often emphasize privacy
and match integrity over premium-feature bypasses.

### Flows to trace end to end

1. **Onboarding** — phone/email/social signup, age gate, photo/selfie verification, gender,
   orientation, relationship goals, location permission, notification permission, contacts sync.
2. **Discovery and matching** — set preferences/filters → browse stack → like/pass/superlike/
   receive like → mutual match → conversation → date/meet. Include rewind, travel mode, boost,
   “who liked me”, daily limits and rematch/rematch-after-unmatch policy.
3. **Messaging and media** — send text/photo/voice/video/GIF/location, edit/delete, read
   receipts, unmatch, block, report, screenshot/expiry behavior, push notification previews.
4. **Premium and consumables** — subscribe/upgrade/downgrade/cancel/refund/restore purchase,
   boost/rose/superlike packs, coins/gifts, free trial, promotional/referral offers. Map external
   stores (Apple/Google) and payment providers.
5. **Trust and safety** — report, block, mute, verification review, moderation queue, appeal,
   ban/unban, device/account ban evasion.
6. **Privacy and account lifecycle** — visibility/incognito, hide distance/active status,
   disable/deactivate/delete, data export, phone/email change, contacts discovery, linked logins,
   active sessions/devices.
7. **Live/gift features** (if present) — live room roles, buy/send gift, creator earnings, payout,
   refund/chargeback, moderator powers.

### Actors, objects and states

- **Actors:** self, matched user, non-matched user, blocked/unmatched user, deactivated/deleted
  user, banned user, premium user, free user, verifier/moderator/support, payment provider,
  bot/scammer. Use controlled A/B accounts; do not interact with real users beyond program rules.
- **Objects/ledgers:** profile (bio, photos, age/DOB, gender, orientation, preferences, height,
  location), swipe/like/pass/superlike record, match, conversation, message/media/voice note,
  report/block, verification submission/badge, subscription/entitlement, boost/consumable
  balance, coin/gift ledger, payout, referral, push token, session/device, audit log.
- **States:** profile draft/active/paused/deleted; match pending→matched→unmatched/blocked;
  verification pending→approved/rejected; subscription trialing→active→canceled/expired/refunded;
  boost purchased→active→expired. Treat consent, block and deletion as security-relevant state.

### Invariants

- **Consent:** a match exists only after mutual affirmative action; a user cannot create, force,
  edit, revive or view a match/conversation without the required counterpart action.
- **Profile authority:** a user can edit only their own profile; sensitive fields (age/DOB,
  verification badge, premium/plan, visibility, gender/orientation, location) cannot be mass
  assigned, forged by client payload, or changed through old/mobile/GraphQL aliases.
- **Privacy:** non-public fields (exact DOB, email/phone, precise location/coordinates, distance
  below product threshold, orientation, preferences, who-liked list, hidden photos, block list,
  moderation notes) are not exposed to non-owners, non-matches or unauthorized roles through
  response bodies, GraphQL field selection, search, exports, notifications or media URLs.
- **Block/unmatch/delete is terminal for access:** blocked, unmatched, deactivated, deleted or
  banned users lose conversation, profile, media, feed, notification and active-session access
  according to policy; they cannot silently reappear under a new ID/device/session.
- **Verification is server-decided:** a badge or verified status requires approved server-side
  verification; clients cannot self-mark, reuse another user's verification or bypass review.
- **Entitlement and consumables:** plan/feature checks happen server-side per action; one
  purchase/webhook grants once; trails cancel/refund correctly; boost/rose/coin counts cannot go
  negative, duplicate or be replayed; restore-purchase is bound to the right store account.
- **Location integrity:** location used for discovery is server-validated according to product
  policy; responses do not leak more precision than the product promises. Most GPS spoofing,
  social engineering and automated scans are excluded by many programs — check policy and focus
  on actual data exposure/authorization impact.
- **Media authority:** private photos, blurred/unblurred assets, voice notes, self-destructing
  media and verification selfies enforce the same visibility check as the owning profile, including
  thumbnails, CDN URLs, EXIF, range requests and deleted-object caches.
- **Trust and safety:** reports are confidential and not visible to the reported user; users
  cannot moderate/review their own report, unmask a reporter, or issue bans/verification changes.

### High-yield test ideas

- **Match and conversation state machine:** replay like/match creation with another user's
  `match_id`/`conversation_id`; create a conversation before a match; edit match state via
  PUT/PATCH; like after being blocked or after unmatch; race block + like, swipe + match, or
  match + unmatch; check whether a superlike/boost/rewind can be reused or charged oddly.
- **Profile IDOR/BOLA and GraphQL projection:** swap user/profile IDs in REST, GraphQL, batch,
  export, share links, deep links, old API versions and mobile endpoints; request hidden fields
  or nested objects (`email`, `phone`, `location`, `last_active`, `likes`, `premium`, `photos`,
  `verification`) via field selection; test parameter pollution and duplicate JSON keys.
- **Location privacy (controlled accounts only):** set A at a known test location and query nearby
  as B; compare returned fields (lat/lng, geohash, distance, place name, last active) with the
  product promise. Test travel-mode setter, server-side location validation, location update
  history, location field in push/email, image EXIF/GPS and third-party map URLs. Never use
  another person's real location or persist tracking across sessions.
- **Private media:** fetch photo/video/voice URLs with no cookie, another user's token, expired
  token, modified object ID, CDN raw URL, alternate size or old object key; check verification
  selfies, blurred originals, hidden albums and deleted/unmatched media. Inspect EXIF/GPS and
  server-side image-resize endpoints.
- **Premium/paywall:** send `plan`, `premium`, `tier`, `entitlement`, `expires_at`, `boost_count`,
  `roses`, `coins` or store receipt fields from client; restore a receipt to another account;
  cancel then race entitlement use; abuse free trial/referral; replay purchase webhook; test
  platform purchase verification and refunded entitlement state. Program policies may rank
  paywall bypass below data-exposure findings — read before spending time.
- **Block/unmatch/deactivation:** after B blocks A (or A unmatches), call conversation read/send,
  media fetch, profile view, search, likes, match list and push registration from A; reactivate
  and old session; delete and re-register with same phone/email/device; appeal/ban race.
- **Verification and moderation:** swap verification target ID, upload someone else's selfie,
  mark own badge, repeat a used verification token, access moderation queue/notes as normal user,
  IDOR reported content or appeal endpoints, inspect whether `reason`/reporter identity leaks.
- **Account lifecycle:** change phone/email and use old recovery/session; link social login to an
  existing account without proof of ownership; contacts upload disclosure; data export includes
  other users' data; active session list/revoke; password reset tokens and deep-link handling.
- **Enumeration/scraping:** check whether search/discovery/contact sync/mobile APIs expose user
  existence, phone/email, profile data or mass enumeration. Stay within rate/automation rules and
  stop at minimal proof; do not harvest real user data.

### Dating program research cues (2026-12-28)

- **Tinder** (`https://hackerone.com/tinder`) — public bounty program. Its fetched policy lists
  areas of interest including non-public sensitive user data exposure, account takeover, editing
  another user's data, **forcing a match with a user** and **precise user location exposure**;
  premium/paywall bypass is explicitly lower priority than data compromise. The policy also
  excludes, among other things, automated-tool reports, social engineering, most GPS spoofing,
  mass account creation and theoretical issues. Re-check policy before testing.
- **Match Group** (`https://hackerone.com/match`) — public page states its VDP covers Match.com,
  Meetic, Plenty of Fish (POF) and OkCupid brands; **Meetic** (`https://hackerone.com/meetic`)
  and **POF** (`https://hackerone.com/pof`) have their own HackerOne pages. The fetched POF policy
  is invitation-only, allows `*.pof.com` plus listed mobile apps, and prohibits automated testing;
  check invitation status and the exact policy before sending traffic.
- **Bumble** (`https://hackerone.com/bumble`) — public program page and scoped policy; fetch the
  live policy/scope pages because policy pages are rendered dynamically. **Chaturbate** and
  **Stripchat** appear in the public program/directory results and belong to the adult/live
  category, not mainstream dating only.

## 2. Social, community, creator, live and adult platforms

Use domain pack 2.7 for coins/gifts/payouts and add these app surfaces:

- **Visibility and graph:** public/followers-only/private posts, block/mute, close friends,
  follower approval, groups/communities, stories, disappearing content, archive/deleted content,
  quote/repost, mention notifications. Test old post IDs, CDN originals, GraphQL edges, search
  indexing, feeds, sitemap/SEO endpoints and profile embeds after visibility changes or blocks.
- **Live and rooms:** host/co-host/moderator/viewer roles, room join tokens, chat, gift/coin
  purchase, pin/kick/ban, screen share, recording, replay, private invite-only rooms. Test room
  token reuse, role escalation via socket events, host transfer, gift race and replay, and chat
  history after kick/ban/room end.
- **Creator monetization:** subscriptions/tips/pay-per-view, earnings hold, payout, chargeback
  clawback, tax/KYC data, affiliate/referral attribution. Verify one payment = one grant, payout
  only from cleared earnings, and one creator cannot access another's earnings/DMs/dashboard.
- **Moderation and age/geo controls:** age gate, content warnings, geo-blocking, moderation
  queues, appeals, copyright/takedown flows. Test bypass by changing request fields/headers,
  old mobile clients, CDN, VPN/country header, deep links and direct API calls; check whether
  reports/moderation notes leak.
- **Adult/live privacy:** performer legal name/address/payment data, private show tokens, tip
  goals, fan-only media, screenshots/recording controls and payout identity are high-value; use
  own test accounts and never access real performers'/users' data beyond the minimum PoC.

## 3. Messaging, realtime, UCaaS and telecom apps

- **Conversation membership:** 1:1, group, channel, broadcast and guest rooms; invites, join
  links, leave/kick, history visibility for new members, message edit/delete, reactions, pins,
  files, search and export. Swap conversation/tenant IDs; test socket subscribe/send/event-authz
  after removal, block, expiry or token rotation; check token audience/scope and cross-tenant
  isolation.
- **Push and presence:** push token registration under another user/device, notification
  previews leaking message content, presence/read-receipt integrity, contact discovery, contact
  sync uploads and directory enumeration.
- **Calls and recordings:** room join tokens, host/moderator controls, PSTN/SIP bridging,
  recording consent/access, voicemail, transcription, call-history export, toll-fraud/credit
  abuse, international/destination restrictions.
- **Telecom account controls:** line ownership, SIM/eSIM activation and swap, number port-out,
  account PIN/security question, forwarding, international roaming, family plan and sub-user
  permissions, support impersonation. Verify changes require server-side ownership and that a
  lower role cannot add a device, line or forwarding destination.

## 4. Developer platforms, cloud/SaaS and AI apps

- **Org/tenant and role boundary:** invite/seat/role changes, team/project transfer, guest/cross-
  org access, SSO/SCIM domain capture, org discovery, audit log/export visibility, deleted/transfer
  state. Test lower roles against admin endpoints, nested resources, GraphQL, REST v1/legacy,
  search/indexing and support tools.
- **Credentials and supply chain:** personal access tokens, OAuth apps, deploy keys, CI secrets,
  environment variables, webhook signing secrets, runner tokens, package registries, preview
  deployment URLs and build logs. Verify scope, expiry, revocation and audience; look for secret
  exposure via logs, artifacts, fork PRs, redirected deploys or shared caching.
- **Usage, credits and AI:** metering, plans, seat/proration, free credits/trials, model access,
  tool/function credentials, RAG/tenant isolation, file/conversation share links, agent actions.
  Test client-supplied usage/plan/credit, webhook replay, race conditions and permission drift
  between user, workspace and API key.

## 5. Enterprise, industrial, IoT, telecom hardware and health apps

- **Device lifecycle:** claim/activation code, factory reset/re-provisioning, binding to
  account/tenant, sharing/delegation, firmware update channel/signature, certificate/key storage,
  telemetry, maintenance mode and device decommission. Test another user's device ID, old owner
  sessions, unclaimed-device race, region/firmware downgrade and telemetry export authz.
- **Remote support and B2B roles:** support impersonation/consent, site/admin hierarchies,
  subcontractor access, maintenance windows, remote commands, report/export permissions and
  audit logs. Check whether a ticket/device ID alone grants cross-account access.
- **Health and regulated records:** patient/member/tenant boundaries, provider vs patient vs
  insurer roles, appointments, intake/consent, records, billing/claims and exports. Verify
  consent/authorization on every record and attachment, audit trails and minimum-necessary data.

## 6. Cross-app surface checklist

- **Mobile clients:** Android/iOS apps may call older APIs, expose extra GraphQL fields or use
  different auth. Check deep links/universal links, exported components, WebViews, embedded
  secrets (only if policy considers impact), certificate pinning, root/jailbreak checks, biometric
  fallback, push token binding, local cache/offline queue and app attestation. Mobile policy
  exclusions vary by program.
- **Identity and sessions:** social/SSO linking, email/phone verification, account merge,
  recovery/OTP/2FA, device/session list and revoke, support/impersonation, role downgrade and
  offboarding. Verify every session/token is revoked when required and cannot be replayed across
  users/tenants.
- **Auth and transport trust:** client-supplied role/plan/location/owner/status fields, hidden
  fields, duplicate JSON, HTTP parameter pollution, method/path tampering, legacy API versions,
  GraphQL directives/aliases/batch, malformed content types and parser normalization that creates
  a different identity than the one checked.
- **Media, CDN and caches:** signed/unsigned URLs, token scope/expiry, resized derivatives,
  EXIF/metadata, range requests, redirects, private buckets, stale CDN after visibility change or
  delete, thumbnails/previews and export archives.
- **Webhooks, integrations and async jobs:** signature/timestamp/nonce/replay, callback URL SSRF,
  out-of-order events, retries, queue duplication, race between payment/entitlement/notification
  and idempotency-key reuse. Use server-state/ledger verification, not only HTTP status codes.

## Evidence and closure

Use the same coverage contract as `business-domain-playbooks.md`: critical flows/invariants end
`completed`/`partial` or `blocked` after bypass, with no `pending`/`running` critical rows.
For app-specific results record the actor A/B, object IDs, state before/after from both accounts,
raw request/response (redacted), media fetch context (cookie/no cookie), policy URL/version and
server timestamp. Findings link to flow and invariant IDs in `workflow/business-coverage.json`.

## Research basis

- HackerOne public directory, top-resolved and recently launched `offers_bounties` views fetched
  2026-12-28: <https://hackerone.com/directory/programs>.
- HackerOne Help Center, *Directory* (filters are program features and asset type; accessed
  2026-12-28): <https://docs.hackerone.com/en/articles/8410373-directory>.
- Tinder HackerOne policy: <https://hackerone.com/tinder>; Plenty of Fish policy:
  <https://hackerone.com/pof>; Match Group page: <https://hackerone.com/match>; Bumble:
  <https://hackerone.com/bumble>; Meetic: <https://hackerone.com/meetic>.
- [hackerone-program-research.md](hackerone-program-research.md) for the date-stamped snapshot,
  category examples and query workflow.
- PortSwigger Web Security Academy and OWASP WSTG/API Top 10 as listed in
  `business-domain-playbooks.md`.
