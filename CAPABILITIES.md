# Capability Matrix and Limits

Verified on this Windows host on 2026-12-28. This file records what the suite can actually do, not marketing claims.

## Bottom line

- The suite has **broad coverage** of web/API reconnaissance, fuzzing, injection testing, auth/JWT/OAuth testing, exploitation frameworks, reverse engineering, Android/APK and Python-based AD/cloud tasks.
- It **cannot hack everything**: no toolkit guarantees a finding against an unknown target. Zero-days, unpublished vulnerabilities, custom protocols, hardware/RF, kernel/firmware specifics and target-specific business logic still require research, source/artifact analysis and custom PoCs.
- The `artk-*` skills are playbooks and routing. Execution quality depends on the live tools below, target access, credentials, network reachability and the operator's judgment.
- Docker Desktop must be running for the container-backed wrappers (`msfconsole`, `msfvenom`, `hydra`, `whatweb`, `wpscan`, `testssl`, `whois`, `smbclient`, `ldapsearch`, `masscan`, `dnsenum`, `fierce`, `socat`, `proxychains4`). If Docker is stopped, those commands fail.

## Working tools (verified)

| Category | Installed and verified | Notes |
|---|---|---|
| Web/API recon and crawling | `nmap`, `naabu`, `httpx` (ProjectDiscovery), `katana`, `gau`, `waybackurls`, `subfinder`, `amass`, `dnsx`, `tlsx`, `cdncheck`, `asnmap`, `uncover`, `notify` | Use `C:\Users\PC\bin\artk-bin\httpx.exe` (or the extensionless `httpx` shim there), not the Python `httpx` CLI |
| Content discovery / params | `ffuf`, `gobuster`, `feroxbuster`, `dirsearch` v0.5.0, `arjun` | `dirsearch` works but prints one pip dependency warning (`pyopenssl` pin); Python broke that pin to keep `mitmproxy`/`cryptography` working |
| Vulnerability scanning | `nuclei` v3.11.1 + **14,933 YAML templates** (`C:\Users\PC\AppData\Roaming\nuclei\nuclei-templates`, 47 MB), `nikto`, `whatweb` 0.5.5 (Docker), `wpscan` (Docker) | `nuclei -update-templates` failed on this host due a temp-path issue; templates were installed from the project archive directly |
| API-specific | `schemathesis` 4.36.5 (OpenAPI), `newman` 6.2.3 (Postman), `mitmproxy` 12.3.2, `tools/web/jwt-toolkit.py`, `tools/web/header-analyzer.py`, `tools/web/session-ingest.py` (HAR 1.2 / Burp XML / raw HTTP actor sessions), `tools/web/logic-harness.py` (declared sequence/matrix/ledger checks, baseline-vs-burst and multi-request H1 races), `tools/web/race-tester.py` (HTTP/1.1 last-byte sync + HTTP/2 single-write bursts; `h2` 4.4.1 on Python 3.12), `graphql-core`, `pyjwt`, `httpx` Python library | `jwt-toolkit.py` covers decode, `none`, RS256→HS256 confusion, crack, tamper and forge. `session-ingest.py` and `logic-harness.py` have stdlib-only dependencies for H1 (YAML specs need PyYAML); H2 needs `h2`. All three were exercised end to end by the local business-logic benchmark on 2026-12-28 |
| Injection | `sqlmap`, `wapiti` (Python package, CLI runs), `dalfox`, `ffuf` | `commix`, `tplmap`, `wfuzz` are not installed |
| TLS | `testssl` 3.2rc4 (Docker), `sslyze` (Python package/CLI), `tlsx`, `openssl` | `sslyze --version` output is empty on this host; package import and CLI exist |
| Exploitation / password | `msfconsole` (Docker `strm/metasploit`, Framework 6.1.41-dev), `msfvenom` (payload generation verified with exit 0), `hashcat` 8.1.0, `hydra` (Docker) | Metasploit wrappers remove the stale `/opt/msf/.ruby-version`; a harmless `ruby-3.0.2` RVM warning may still print. `john` is not installed |
| Windows/AD Python | `impacket` 0.13.1 Python library (example scripts ship as package data, not PATH binaries), `ldap3`, `ldapdomaindump`, `ldd2bloodhound`, `scapy` | `smbclient`, `ldapsearch`, `dnsenum`, `fierce`, `masscan`, `socat`, `proxychains4` are available in the `artk/kali-extra` Docker image |
| Reverse engineering / pwn | Ghidra (`C:\Users\PC\bin\ghidra` with `ghidra.bat`, `ghidraRun.bat`, `analyzeHeadless.bat` shims), `radare2`/`r2`, `gdb`, `objdump`, `strings`, `pwntools` (Python `pwn`), `ropper`, `capstone`, `unicorn`, `exiftool`, `chisel` | Ghidra GUI needs a desktop session; `analyzeHeadless.bat` is for scripted analysis |
| Mobile | `adb` 1.0.41 (platform-tools 37.0.3), `frida` 17.27.6, `objection`, `apktool` 3.0.3, `jadx`, `androguard`, `apkutils`, `apkInspector` | `adb` works; no physical device/emulator was connected during verification. iOS dynamic analysis needs macOS/Xcode |
| Cloud / code / containers | `trivy` 0.77.0, `bandit`, `boto3`, `azure-identity`, `google-cloud-storage`, `docker` 29.8.0 | Cloud **CLIs** (`aws`, `az`, `gcloud`), `prowler`, `scoutsuite`, `cloud_enum`, `helm`, `semgrep`, `checkov` are not installed |
| Wordlists / templates | `redteam-toolkit/wordlists/` (18 dirs: API, web, cloud, AD, mobile, `business-logic`, etc.), `wordlists/web/jwt-secrets.txt` (curated starter list), `templates/bug-bounty/` (worksheet, `business-coverage.json` flow/invariant tracker, report, `logic-harness-spec.json`) | Use larger lists (e.g. rockyou) for real password/JWT cracking |

## Docker-backed images already cached

`artk/kali-extra` (hydra, smbclient, ldapsearch, masscan, dnsenum, fierce, socat, proxychains4),
`strm/metasploit` (msfconsole, msfvenom), `wpscanteam/wpscan`, `drwetter/testssl`,
`artk/whatweb`, `artk/whois`, `kalinux/kali-rolling` and others. The `kali-extra` image does **not**
contain nmap, sqlmap, ffuf, gobuster, feroxbuster, dirsearch, arjun, john, hashcat, aircrack-ng,
bettercap, tshark, tcpdump, responder, enum4linux, netexec, evil-winrm, wfuzz, chisel or impacket —
use the Windows-native tools listed above.

## Known gaps

- **Wireless/RF/network capture:** no `aircrack-ng`, `bettercap`, `tshark`, `tcpdump`, `responder`, or native wireless adapter tooling installed.
- **AD GUI/CLI suites:** no `enum4linux`, `enum4linux-ng`, `netexec`/`cme`, `evil-winrm`, BloodHound CLI/GUI, or smbclient on PATH (Docker `smbclient` is available); `impacket` provides the Python library and bundled example scripts.
- **Exploit database:** no `searchsploit`/ExploitDB clone (GitHub clone was empty/timed out); use `msfconsole` modules, nuclei templates and manual research.
- **Password cracking:** `hashcat` works; `john` is missing.
- **Code/IaC scanning:** `bandit` and `trivy` only; `semgrep` and `checkov` installation timed out and is not present.
- **Cloud hygiene:** Python SDKs only; no `aws`/`az`/`gcloud` CLI, Prowler, ScoutSuite or CloudEnum.
- **Mobile:** `adb`, `frida`, `objection`, `jadx`, `apktool`, and `androguard` are installed, but there is no MobSF/Drozer, no emulator/device verified, and no iOS toolchain on Windows.
- **Optional web tools:** Burp Suite, OWASP ZAP, kiterunner (no Windows release), InQL, clairvoyance, `wfuzz`, `restler-fuzzer`, `commix`, `tplmap` are not installed. The API skill gives fallbacks.
- **Zero-days / target-specific logic:** no skill bundle can supply unknown exploits or guarantee findings.

## Toolchain notes

- `C:\Users\PC\bin\artk-bin` holds the native binaries; `C:\Users\PC\bin\artk-env.sh` adds them to PATH in Git Bash. The `httpx` shim in `artk-bin` prevents Python's `httpx` CLI from shadowing ProjectDiscovery `httpx`.
- `pip check` currently reports one intentional warning: `dirsearch 0.5.0 requires pyopenssl==26.1.0` while `pyopenssl 26.5.1` is installed to stay compatible with `cryptography 50.0.2`/`mitmproxy`.
- Run the narrow version probes in this file's history if a tool appears missing; PATH order matters for `httpx`.
- On this host `python` is Python 3.12 with `h2` 4.4.1, `httpx` 0.28.1, `hpack` and `hyperframe`; `python3` resolves to a separate Python 3.14 install without `h2`. Use `python` for `race-tester.py --mode h2` and other toolkit Python scripts that need those packages.

## Using the suite for an API target

Use `artk-api-pentest` (see `redteam-toolkit/methodology/api-pentest.md` for the full workflow and verified command cookbook), plus `artk-recon`, `artk-auth-test`, `artk-exploit` and REA for mobile/binary artifacts. `artk-pentest` routes broader web/infra work.

## Business logic, race conditions and bug bounty

Use `artk-bug-bounty` (`redteam-toolkit/methodology/bug-bounty.md`) for program selection, recon, validation, duplicate avoidance and report quality in the 2026 AI-report era. Use `artk-business-logic` (`redteam-toolkit/methodology/business-logic.md`, plus `skills/artk-business-logic/references/business-domain-playbooks.md`, `app-type-playbooks.md` for dating/social-discovery, live/media, messaging/UCaaS, developer/cloud/AI and enterprise/IoT/health app surfaces, and `hackerone-program-research.md` for HackerOne directory filters, a dated 2026-12-28 landscape snapshot and program-policy mining) for business-domain research, state-machine, invariant, mass-assignment, economic-abuse and race-condition testing, with the worksheet/report/spec/flow-coverage templates in `redteam-toolkit/templates/bug-bounty/`, wordlists in `redteam-toolkit/wordlists/business-logic/`, and native tools `session-ingest.py`, `logic-harness.py` and `race-tester.py` under `redteam-toolkit/tools/web/`.

Local verification (2026-12-28): the intentional loopback lab `redteam-toolkit/lab/business-logic/` plus `benchmark.py` generated real actor HARs, ingested them into a session, and ran the declarative spec with H1 bursts. Vulnerable mode detected 9/9 planted flaws with 0 misses and 0 false positives (coupon race 12/12 burst successes vs 1 sequential baseline; transfer race 2/2 vs 1 baseline; multi-request refund/cancel 4/4 with `max_success` 1; ledger assertions caught duplicate effects); `--safe` mode reported 0/9 findings with one success per race (coupon 1/12 + 11×409, transfer 1/2 + 1×409, refund/cancel 1/4 + 3×409). Unit and integration tests for HAR/Burp/raw ingestion, raw export, matrix expansion/extraction, multi-request validation/reporting, and vulnerable-vs-safe lab behavior passed (10 tests). These are known-flaw, local-only checks: the harness evaluates declared invariants rather than discovering business rules, findings are candidates requiring server-state confirmation, and PortSwigger Web Security Academy, OWASP Juice Shop, WebGoat or production targets were not benchmarked. Output sessions/requests contain live secrets and must not be committed. Coverage note: the local lab exercises e-commerce/SaaS-style flows only; the dating/social-discovery, live/media, messaging/UCaaS and enterprise/IoT playbooks are research-backed from public program policies, not benchmarked against a local fixture yet.
