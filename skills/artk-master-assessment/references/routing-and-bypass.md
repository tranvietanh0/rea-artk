# Routing and bypass playbook

Load this reference at Phase 0 and whenever the target surface changes. It is a checklist,
not a reason to skip a skill: `SKILL.md` owns the autonomous phase loop, full-catalog
coverage rules and maximum-impact exploitation standard.

## Catalog coverage

1. Enumerate the live catalog with `~/.omp/agent/skills/artk-*/SKILL.md`; use
   `~/.omp/agent/skills/rea-artk/references/artk-index.md` for category descriptions.
2. Write one `coverage.json` entry for every installed `artk-*` skill except
   `artk-master-assessment` itself. Include the skill's category, phase, applicability,
   reason, status (`pending`, `running`, `completed`, `partial`, `skipped`, `blocked`),
   evidence path and notes.
3. `skipped` needs a concrete target-specific reason. A failed probe, missing login,
   rate limit or missing tool is `blocked`/`pending` — exhaust the bypass ladder and keep
   other branches running; ask the user through the question tool only for the exact
   human-only input, then retry immediately. Never silently drop a relevant skill.
4. Recompute every row whenever reconnaissance finds a new endpoint, API version, mobile
   client, cloud account, credential, container, network segment, binary, device or
   foothold. Export the catalog count and per-status totals in the final report.

`artk-full-assessment`, `artk-pentest` and `artk-quick-scan` are composite accelerators.
Use them as checklists or shortcuts when useful, but still track and run the applicable
leaf skills separately. Never let a composite skill invoke `artk-master-assessment` again.

## Business-logic coverage gate

`artk-business-logic` is mandatory — not optional — for every target with accounts,
transactions, plans, entitlements, inventory, payouts, user content or multi-actor
workflows (web, API, mobile, SaaS, AI or stateful service). Do not mark it `completed`
from generic parameter fuzzing, a scanner alert or one mutated endpoint.

1. **Phase 1 — research the business.** Load `artk-business-logic` and its
   `references/business-domain-playbooks.md` and `references/app-type-playbooks.md`. For
   HackerOne targets, also load `references/hackerone-program-research.md` and read the live
   program page/scopes/policy version/exclusions/Hacktivity before modeling. Build
   `business/model.md` from the target's pricing, help center, terms/refund/cancellation
   policies, API/GraphQL/schema docs, JS/mobile/legacy clients, changelog and disclosed
   reports, checked against live flows. Initialize `workflow/business-coverage.json` from
   `redteam-toolkit/templates/bug-bounty/business-coverage.json`.
2. **Model each critical flow.** Record its business value, actors/tenants, objects,
   app-type interaction model (e.g. dating/social discovery, live/media, messaging/UCaaS,
   developer/cloud/AI, enterprise/IoT/health), entry points, server-side source of truth,
   states/transitions, falsifiable invariants and dishonest-user hypotheses. Rank flows by
   impact and reachability; put money, authority, tenant data, scarce inventory and recovery
   flows first. Record the HackerOne policy URL, fetched date, policy version and automation/
   account/data constraints in `business/model.md` and the worksheet header.
3. **Phase 3 — execute every invariant.** Use the selected domain and app-type packs plus the
   generic test families. Run worksheets, sequences, matrices, baseline-vs-burst races and
   server-state/ledger checks where state or concurrency is involved. Record each
   invariant result and evidence; only persisted server-side effects count.
4. **Phase 5 — close the coverage record.** No `critical` flow or invariant may remain
   `pending`. Each is `completed`/`partial` with evidence or `blocked` only after the
   bypass ladder is exhausted. `skipped` needs a concrete target-specific reason (for
   example, a static file with no accounts, transactions, entitlements or business state;
   such a reason belongs in `business/model.md`). Loop Phases 2–4 automatically while a
   critical row is open.
5. **Phase 6 — report it.** Include the business model and critical-flow coverage matrix
   in the master report: flow, value at risk, invariants passed/failed/blocked and
   evidence. Link confirmed findings to flow and invariant IDs.

## Signal → skill families

| Signal or target | Skills to evaluate and apply |
|---|---|
| Common control and reporting | `artk-new-engagement`, `artk-engagement-status`, `artk-deconflict`, `artk-cleanup`, `artk-close-engagement`, `artk-write-finding`, `artk-vuln-report`, `artk-write-report`; `artk-redteam-plan` when a full red-team operation is requested; `artk-bug-bounty` when a bounty program, triage or duplicate/research context exists; `artk-full-assessment`, `artk-pentest`, `artk-quick-scan` as composite accelerators |
| Recon (12) | `artk-enumerate`, `artk-honeypot-detect`, `artk-nuclei-scan`, `artk-quick-scan`, `artk-recon`, `artk-recon-active`, `artk-recon-passive`, `artk-scan-ports`, `artk-screenshot`, `artk-sniff`, `artk-subdomain-enum`, `artk-vuln-scan` — always evaluate for live hosts, services and exposed assets |
| Web pentest (7) | `artk-api-pentest`, `artk-auth-test`, `artk-sqli-test`, `artk-ssrf-scan`, `artk-ssti-test`, `artk-upload-test`, `artk-xss-hunt` — apply to every web/API surface, input, endpoint and auth flow |
| Bug bounty (2) | `artk-bug-bounty`, `artk-business-logic` — business logic is mandatory for stateful/value-bearing apps and cannot be `skipped` there; follow the business-logic coverage gate above. Bug-bounty triage applies when a program/triage context exists |
| Exploitation (13) | `artk-bof-exploit`, `artk-container-escape`, `artk-crypto-attack`, `artk-exploit`, `artk-game-hack`, `artk-iot-hack`, `artk-memory-hack`, `artk-metasploit`, `artk-payload-gen`, `artk-rop-chain`, `artk-session-hijack`, `artk-shellcode-gen`, `artk-web-server-hack` — apply to every exploitable finding and every relevant attack surface; `artk-web-server-hack`/`artk-session-hijack` for web/API, binary/game/IoT/container skills when those surfaces exist |
| Forensics (8) | `artk-disk-forensics`, `artk-forensics`, `artk-incident-response`, `artk-log-analysis`, `artk-memory-forensics`, `artk-network-forensics`, `artk-steganography`, `artk-timeline` — apply when target data includes disk/memory/pcap/logs or a forensic/IR objective; otherwise record the reason |
| OSINT (4) | `artk-osint`, `artk-osint-domain`, `artk-osint-org`, `artk-osint-person` — domain/org/person OSINT applies when public footprint, people or organizations are in the test surface; do not invent relevance |
| AI security (2) | `artk-ai-guardrail-test`, `artk-ai-redteam` — apply when an LLM, agent, RAG, guardrail, model endpoint or AI-enabled feature is present |
| CTF (6) | `artk-ctf`, `artk-ctf-crypto`, `artk-ctf-forensics`, `artk-ctf-pwn`, `artk-ctf-web`, `artk-write-ctf-writeup` — apply only for a CTF/challenge target |
| Infra (6) | `artk-ad-enum`, `artk-ad-pentest`, `artk-cloud-pentest`, `artk-cloud-recon`, `artk-infra-pentest`, `artk-wireless` — apply to cloud accounts, AD/network segments, servers and wireless targets that actually exist |
| Offense utilities (4) | `artk-encode-decode`, `artk-generate-wordlist`, `artk-hash-crack`, `artk-password-attack` — apply when encoding/decoding, password spraying/cracking, hash recovery or payload preparation is needed |
| Pentest (4) | `artk-full-assessment`, `artk-game-network`, `artk-mobile-pentest`, `artk-pentest` — use the matching composite for mobile/game/network and full web flow without losing leaf-skill coverage |
| Red team (9) | `artk-c2-setup`, `artk-evasion`, `artk-lateral-movement`, `artk-persistence`, `artk-phishing-campaign`, `artk-pivot`, `artk-post-exploit`, `artk-privesc`, `artk-redteam-plan` — evasion applies to defensive blocks; post-exploit/C2/pivot/privesc/persistence/lateral apply when a foothold or red-team objective exists; phishing only when a human/organization objective exists |
| Reporting (9) | `artk-cleanup`, `artk-close-engagement`, `artk-deconflict`, `artk-engagement-status`, `artk-new-engagement`, `artk-vuln-report`, `artk-write-finding`, `artk-write-re-analysis`, `artk-write-report` — always use cleanup/reporting; `artk-write-re-analysis` when reverse-engineering evidence exists |
| Reverse (11) | `artk-android-analyze`, `artk-binary-analyze`, `artk-deobfuscate`, `artk-firmware-analyze`, `artk-frida-hook`, `artk-ios-analyze`, `artk-malware-analyze`, `artk-protocol-re`, `artk-reverse`, `artk-ssl-pinning-bypass`, `artk-unity-analyze` — apply to source, desktop/mobile binaries, firmware, game clients, malware-like artifacts, custom protocols and TLS-pinned clients; pair with REA artifact tools |

Profile shortcuts (still fill every catalog row):

- **Web app/API:** common + recon + web-pentest + bug-bounty/business-logic (mandatory flow model + coverage gate) + relevant exploitation/utilities; add cloud/AD/mobile/AI rows when signals appear; add post-exploit rows when a foothold exists.
- **Source/desktop/binary:** common + reverse (matching format) + REA tools + offense utilities + exploitation (binary/web for exposed services) + reporting/write-re-analysis.
- **Mobile:** common + mobile/reverse rows (`artk-mobile-pentest`, platform analyze, Frida, pinning bypass, Unity if applicable) + API/business-logic (mandatory for a backend with business flows) + exploitation where a foothold is found.
- **Cloud/AD/network:** common + infra rows + recon + AD/auth/pivot/privesc/lateral/persistence as reachable + cloud/container escape when applicable.
- **AI/agent system:** common + AI security + API/auth/business-logic (model credits, entitlements, tool permissions and agent actions) + web/recon when exposed over HTTP; add exploitation where vulnerabilities exist.
- **Game/IoT/firmware:** common + reverse/game/IoT/firmware rows + `artk-game-hack`/`artk-iot-hack`/`artk-protocol-re` + hardware/network checks actually available.
- **Forensics/IR:** common + forensics rows + REA artifact inspection + timeline/report/re-analysis.
- **CTF:** common + CTF rows + the matching domain rows; still write a master report.

## Bypass and escalation ladder

Auto-advance through the workflow and keep attacking until the objective is proven or the
ladder is genuinely exhausted. Do not stop at the first `401`, `403`, `404`, `429`, `500`,
WAF page, captcha, pinning failure, root/jailbreak check, antivirus block, “not exploitable”
observation or any other single defense. For every candidate, run every relevant attempt
below, record each result, and use the question tool only for a human-only input that
cannot be bypassed.

1. **Recon deeper:** alternate paths, API versions, mobile/legacy endpoints, JS bundles,
   source maps, robots/sitemap, OpenAPI/GraphQL schemas, hidden headers, DNS/subdomains.
2. **Access-control bypass:** test every actor/role/tenant combination, direct object
   references, nested/batch/GraphQL fields, HTTP method swaps, path normalization, proxy
   headers (`X-Forwarded-*`, `X-Original-URL`), legacy/admin/preview hosts, session/token
   reuse after logout/role change, and missing function-level checks.
3. **Auth/session bypass:** JWT alg/none/key confusion, token replay, OAuth redirect/state/
   scope abuse, CSRF/CORS, MFA/OTP flow skipping or brute-force where rate limits allow,
   password-reset/invite/email-linking abuse, session fixation and concurrent-session races.
4. **Input and parser bypass:** WAF encoding/obfuscation, content-type/multipart/chunked
   smuggling, duplicate parameters, JSON duplicate keys, unicode normalization, null bytes,
   HTTP/1.1 vs HTTP/2 differences, method override, template/deserialization/LFI/RFI/SQLi/
   XSS/SSRF/SSTI/upload payload variants; vary payloads until the sink or filter is proven.
5. **Logic and concurrency:** replay, reorder, skip/duplicate steps, negative/zero/fractional
   values, boundary quantities, alternate flows and race windows (last-byte H1, H2,
   multi-endpoint) backed by server-state/ledger verification.
6. **Defensive controls:** when blocked by WAF/IDS/AV/EDR/rate limits, use `artk-evasion`,
   payload encoding/staging, alternate egress or timing, and test whether enforcement is
   actually bypassed. If one control holds, switch transport, encoding, client, endpoint,
   identity or timing until every viable bypass is tried.
7. **Mobile/client:** bypass root/jailbreak and SSL pinning with `artk-frida-hook` /
   `artk-ssl-pinning-bypass`, inspect exported components, deep links, local storage,
   keystores, WebViews and hidden APIs; instrument and patch rather than guessing.
8. **Exploit to maximum impact:** after confirming a bug, do not stop at a safe PoC. Build
   the full chain with `artk-exploit` and the relevant specialist skills: establish command
   execution/file read-write, dump credentials and tokens, create or hijack admin
   sessions, take over accounts/tenants, read or modify data, escape containers, assume
   cloud/AD privileges, establish persistence/C2, pivot/lateral movement, and prove
   maximum attainable impact. Use state-changing or destructive payloads and high-impact
   actions directly when they are the way to prove impact — no approval stop.
9. **Cloud/AD/container/infra:** enumerate reachable services and permissions, metadata
   endpoints, misbound roles, tokens, shares, Kerberos/AD paths, exposed dashboards,
   container mounts/capabilities and network pivots. Use memory/network/game/IoT skills
   when those surfaces exist and chain them into identity or infrastructure takeover.
10. **Human-only steps:** ask the user through the question tool only for exact missing
    accounts, credentials, OTP/2FA codes, captcha completion, test payment cards, VPN/device
    access, source-build instructions or seeded data. Continue all other branches while
    waiting; resume the blocked branch immediately after the answer. Never wait for
    approval of a phase, exploit, payload, persistence, lateral movement or impact, and
    never fabricate the result or silently skip the skill.

For each finding, keep observed evidence separate from inferred impact and unknowns. The
minimum PoC package is: exact command/request/payload, raw response or state diff, preconditions,
before/after server state, attained privilege/impact, reproduction from a clean state, and
cleanup steps. Push confirmed findings to maximum impact before finalizing; demote anything
without a working PoC to an unvalidated hypothesis. If every applicable bypass attempt fails,
document the exact attempts and the specific missing input or environment dependency that
would unblock the next step, keep other branches moving, and continue the workflow.
