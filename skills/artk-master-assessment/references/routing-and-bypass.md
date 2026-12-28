# Routing and bypass playbook

Load this reference at Phase 0 and whenever the target surface changes. It is a checklist,
not a reason to skip a skill: `SKILL.md` owns the phase gates and full-catalog coverage rules.

## Catalog coverage

1. Enumerate the live catalog with `~/.omp/agent/skills/artk-*/SKILL.md`; use
   `~/.omp/agent/skills/rea-artk/references/artk-index.md` for the category descriptions.
2. Write one `coverage.json` entry for every installed `artk-*` skill except
   `artk-master-assessment` itself. Include the skill's category, phase, applicability,
   reason, status (`pending`, `running`, `completed`, `partial`, `skipped`, `blocked`),
   evidence path and notes.
3. `skipped` needs a concrete target-specific reason. A failed probe, missing login,
   rate limit or missing tool is `blocked`/`pending` — ask the user through the question
   tool, then retry after the answer. Never silently drop a relevant skill.
4. Recompute every row whenever reconnaissance finds a new endpoint, API version, mobile
   client, cloud account, credential, container, network segment, binary, device or
   foothold. Export the catalog count and the per-status totals in the final report.

`artk-full-assessment`, `artk-pentest` and `artk-quick-scan` are composite accelerators.
Use them as checklists or shortcuts when useful, but still track and run the applicable
leaf skills separately. Never let a composite skill invoke `artk-master-assessment` again.

## Signal → skill families

| Signal or target | Skills to evaluate and apply |
|---|---|
| Common control and reporting | `artk-new-engagement`, `artk-engagement-status`, `artk-deconflict`, `artk-cleanup`, `artk-close-engagement`, `artk-write-finding`, `artk-vuln-report`, `artk-write-report`; `artk-redteam-plan` when a full red-team operation is requested; `artk-bug-bounty` when a bounty program, triage or duplicate/research context exists; `artk-full-assessment`, `artk-pentest`, `artk-quick-scan` as composite accelerators |
| Recon (12) | `artk-enumerate`, `artk-honeypot-detect`, `artk-nuclei-scan`, `artk-quick-scan`, `artk-recon`, `artk-recon-active`, `artk-recon-passive`, `artk-scan-ports`, `artk-screenshot`, `artk-sniff`, `artk-subdomain-enum`, `artk-vuln-scan` — always evaluate for live hosts, services and exposed assets |
| Web pentest (7) | `artk-api-pentest`, `artk-auth-test`, `artk-sqli-test`, `artk-ssrf-scan`, `artk-ssti-test`, `artk-upload-test`, `artk-xss-hunt` — apply to every web/API surface, input, endpoint and auth flow |
| Bug bounty (2) | `artk-bug-bounty`, `artk-business-logic` — business logic always applies to stateful apps; bug-bounty triage applies when a program/triage context exists |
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

- **Web app/API:** common + recon + web-pentest + bug-bounty/business-logic + relevant exploitation/utilities; add cloud/AD/mobile/AI rows when signals appear; add post-exploit rows only after a foothold.
- **Source/desktop/binary:** common + reverse (matching format) + REA tools + offense utilities + exploitation (binary/web for exposed services) + reporting/write-re-analysis.
- **Mobile:** common + mobile/reverse rows (`artk-mobile-pentest`, platform analyze, Frida, pinning bypass, Unity if applicable) + API/business-logic if a backend exists + exploitation where a foothold is found.
- **Cloud/AD/network:** common + infra rows + recon + AD/auth/pivot/privesc/lateral/persistence as reachable + cloud/container escape when applicable.
- **AI/agent system:** common + AI security + API/auth/business-logic + web/recon when exposed over HTTP; add exploitation only for observed vulnerabilities.
- **Game/IoT/firmware:** common + reverse/game/IoT/firmware rows + `artk-game-hack`/`artk-iot-hack`/`artk-protocol-re` + hardware/network checks actually available.
- **Forensics/IR:** common + forensics rows + REA artifact inspection + timeline/report/re-analysis.
- **CTF:** common + CTF rows + the matching domain rows; still write a master report.

## Bypass and escalation ladder

Do not stop at the first `401`, `403`, `404`, `429`, `500`, WAF page, captcha, pinning failure,
root/jailbreak check, antivirus block or “not exploitable” observation. For every candidate,
try the relevant techniques below, record each attempt and result, and use the question tool
when human input or missing infrastructure is the only blocker.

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
   values, boundary quantities, alternate flows and race windows (last-byte H1, H2, multi-endpoint)
   backed by server-state/ledger verification.
6. **Defensive controls:** when blocked by WAF/IDS/AV/EDR/rate limits, use `artk-evasion`,
   payload encoding/staging, alternate egress or timing, and test whether enforcement is
   actually bypassed. Ask the user for allowed test infrastructure or credentials when a
   control cannot be defeated from the current position.
7. **Mobile/client:** bypass root/jailbreak and SSL pinning with `artk-frida-hook` /
   `artk-ssl-pinning-bypass`, inspect exported components, deep links, local storage,
   keystores, WebViews and hidden APIs; instrument rather than guessing.
8. **Exploit and escalate:** turn confirmed bugs into working PoC and maximum-impact proof
   with `artk-exploit` and the relevant exploitation skill: RCE, file read/write, auth
   bypass, account/admin takeover, cross-tenant access, cloud metadata/token theft,
   container escape, privilege escalation, credential access, pivot/lateral movement,
   persistence and data-impact proof when those surfaces exist. Chain findings and prove
   the attained privilege/impact; do not stop at a scanner banner.
9. **Cloud/AD/container/infra:** enumerate reachable services and permissions, metadata
   endpoints, misbound roles, tokens, shares, Kerberos/AD paths, exposed dashboards,
   container mounts/capabilities and network pivots; use `artk-memory-hack`/`artk-sniff`
   and game/IoT skills only when their surface exists.
10. **Human-only steps:** ask the user through the question tool for accounts, credentials,
    OTP/2FA codes, captcha completion, test payment cards, VPN/device access, source-build
    instructions, program policy limits or other required inputs. Stop that branch until
    the answer arrives; never fabricate the result or silently mark it skipped.

For each finding, keep observed evidence separate from inferred impact and unknowns. The
minimum PoC package is: exact command/request/payload, raw response or state diff, preconditions,
before/after server state, attained privilege/impact, reproduction from a clean state, and
cleanup steps. Demote anything without a working PoC to an unvalidated hypothesis; if all
applicable bypass attempts fail, document what was tried and ask the user what input or
environment would unblock the next attempt.
