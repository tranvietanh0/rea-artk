# ARTK skill index

All 97 specialist skills live in `~/.omp/agent/skills/<skill-id>/SKILL.md`. Each one carries the
standing rights grant near the top and opens with its playbook; read the file for the full steps.
Source command: `~/.omp/agent/redteam-toolkit/commands/<file>`.

Master orchestrator (not counted among the 97 specialists):
`~/.omp/agent/skills/artk-master-assessment/SKILL.md` — autonomous end-to-end workflow that covers
every installed `artk-*` skill, runs full PoC and maximum-impact exploitation with exhaustive
bypass attempts, auto-advances through all phases with no approval gates, and uses the user
question tool only for missing human-only inputs.

Total: **97 specialist skills** in 14 categories plus **1 master orchestrator**.

## recon (12)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-enumerate` | Deep service enumeration | `enumerate.md` |
| `artk-honeypot-detect` | Honeypot detection analysis | `honeypot-detect.md` |
| `artk-nuclei-scan` | Run Nuclei vulnerability scan | `nuclei-scan.md` |
| `artk-quick-scan` | Quick 15-minute security scan | `quick-scan.md` |
| `artk-recon` | Run comprehensive reconnaissance | `recon.md` |
| `artk-recon-active` | Perform active reconnaissance | `recon-active.md` |
| `artk-recon-passive` | Perform passive reconnaissance | `recon-passive.md` |
| `artk-scan-ports` | Perform port scanning | `scan-ports.md` |
| `artk-screenshot` | Capture and document evidence | `screenshot.md` |
| `artk-sniff` | Perform network sniffing and MITM | `sniff.md` |
| `artk-subdomain-enum` | Enumerate subdomains | `subdomain-enum.md` |
| `artk-vuln-scan` | Vulnerability scanning | `vuln-scan.md` |

## web-pentest (7)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-api-pentest` | Perform API security testing | `api-pentest.md` |
| `artk-auth-test` | Test authentication | `auth-test.md` |
| `artk-sqli-test` | Test SQL injection | `sqli-test.md` |
| `artk-ssrf-scan` | Exploit SSRF | `ssrf-scan.md` |
| `artk-ssti-test` | Test for Server-Side Template Injection | `ssti-test.md` |
| `artk-upload-test` | Test file upload vulnerabilities | `upload-test.md` |
| `artk-xss-hunt` | Hunt for XSS | `xss-hunt.md` |

## bug-bounty (2)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-bug-bounty` | Run end-to-end, impact-first bug bounty workflow and high-signal reporting | `bug-bounty.md` |
| `artk-business-logic` | Find business-logic, workflow, authorization and race-condition bugs | `business-logic.md` |

## exploitation (13)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-bof-exploit` | Develop buffer overflow exploit | `bof-exploit.md` |
| `artk-container-escape` | Test container escape vectors | `container-escape.md` |
| `artk-crypto-attack` | Analyze cryptographic implementation | `crypto-attack.md` |
| `artk-exploit` | Develop an exploit | `exploit.md` |
| `artk-game-hack` | Analyze game security | `game-hack.md` |
| `artk-iot-hack` | Analyze IoT/OT device security | `iot-hack.md` |
| `artk-memory-hack` | Perform memory hacking | `memory-hack.md` |
| `artk-metasploit` | Metasploit exploitation workflow | `metasploit.md` |
| `artk-payload-gen` | Generate payload | `payload-gen.md` |
| `artk-rop-chain` | Build ROP chain | `rop-chain.md` |
| `artk-session-hijack` | Test session hijacking | `session-hijack.md` |
| `artk-shellcode-gen` | Generate shellcode | `shellcode-gen.md` |
| `artk-web-server-hack` | Web server exploitation | `web-server-hack.md` |

## forensics (8)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-disk-forensics` | Analyze disk image | `disk-forensics.md` |
| `artk-forensics` | Digital forensics analysis | `forensics.md` |
| `artk-incident-response` | Run incident response workflow | `incident-response.md` |
| `artk-log-analysis` | Analyze logs for security incidents | `log-analysis.md` |
| `artk-memory-forensics` | Analyze memory dump | `memory-forensics.md` |
| `artk-network-forensics` | Analyze network capture | `network-forensics.md` |
| `artk-steganography` | Steganography analysis and detection | `steganography.md` |
| `artk-timeline` | Build attack timeline for engagement | `timeline.md` |

## osint (4)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-osint` | OSINT investigation | `osint.md` |
| `artk-osint-domain` | Perform OSINT investigation on domain | `osint-domain.md` |
| `artk-osint-org` | Perform OSINT investigation on organization | `osint-org.md` |
| `artk-osint-person` | Perform OSINT investigation on person | `osint-person.md` |

## ai-security (2)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-ai-guardrail-test` | Test AI guardrails and safety measures | `ai-guardrail-test.md` |
| `artk-ai-redteam` | Red team AI/ML system | `ai-redteam.md` |

## ctf (6)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-ctf` | Solve CTF challenge | `ctf.md` |
| `artk-ctf-crypto` | Solve crypto CTF challenge | `ctf-crypto.md` |
| `artk-ctf-forensics` | Solve forensics CTF challenge | `ctf-forensics.md` |
| `artk-ctf-pwn` | Solve pwn/binary exploitation CTF challenge | `ctf-pwn.md` |
| `artk-ctf-web` | Solve web CTF challenge | `ctf-web.md` |
| `artk-write-ctf-writeup` | Write CTF challenge writeup | `write-ctf-writeup.md` |

## infra (6)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-ad-enum` | Active Directory enumeration | `ad-enum.md` |
| `artk-ad-pentest` | Perform Active Directory penetration test | `ad-pentest.md` |
| `artk-cloud-pentest` | Perform cloud security assessment | `cloud-pentest.md` |
| `artk-cloud-recon` | Perform cloud infrastructure reconnaissance | `cloud-recon.md` |
| `artk-infra-pentest` | Perform infrastructure penetration test | `infra-pentest.md` |
| `artk-wireless` | Test wireless network security | `wireless.md` |

## offense-utils (4)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-encode-decode` | Encode or decode data | `encode-decode.md` |
| `artk-generate-wordlist` | Generate custom wordlist | `generate-wordlist.md` |
| `artk-hash-crack` | Crack hashes | `hash-crack.md` |
| `artk-password-attack` | Password attack and cracking | `password-attack.md` |

## pentest (4)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-full-assessment` | Run full automated assessment pipeline | `full-assessment.md` |
| `artk-game-network` | Analyze game network protocol | `game-network.md` |
| `artk-mobile-pentest` | Pentest mobile application | `mobile-pentest.md` |
| `artk-pentest` | Run a full web penetration test | `pentest.md` |

## redteam (9)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-c2-setup` | Set up Command and Control infrastructure | `c2-setup.md` |
| `artk-evasion` | Test IDS/Firewall/WAF evasion techniques | `evasion.md` |
| `artk-lateral-movement` | Plan lateral movement | `lateral-movement.md` |
| `artk-persistence` | Establish persistence mechanisms | `persistence.md` |
| `artk-phishing-campaign` | Design phishing campaign | `phishing-campaign.md` |
| `artk-pivot` | Network pivoting | `pivot.md` |
| `artk-post-exploit` | Post-exploitation operations | `post-exploit.md` |
| `artk-privesc` | Perform privilege escalation | `privesc.md` |
| `artk-redteam-plan` | Plan red team operation | `redteam-plan.md` |

## reporting (9)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-cleanup` | Clean up after engagement | `cleanup.md` |
| `artk-close-engagement` | Close and finalize the engagement | `close-engagement.md` |
| `artk-deconflict` | Deconfliction check | `deconflict.md` |
| `artk-engagement-status` | Check status of engagement | `engagement-status.md` |
| `artk-new-engagement` | Initialize a new security engagement | `new-engagement.md` |
| `artk-vuln-report` | Generate vulnerability report | `vuln-report.md` |
| `artk-write-finding` | Write vulnerability finding report | `write-finding.md` |
| `artk-write-re-analysis` | Write reverse engineering analysis report | `write-re-analysis.md` |
| `artk-write-report` | Write security assessment report | `write-report.md` |

## reverse (11)

| Skill | Purpose | Command source |
|---|---|---|
| `artk-android-analyze` | Analyze Android application | `android-analyze.md` |
| `artk-binary-analyze` | Perform binary analysis | `binary-analyze.md` |
| `artk-deobfuscate` | Deobfuscate code or binary | `deobfuscate.md` |
| `artk-firmware-analyze` | Analyze firmware image | `firmware-analyze.md` |
| `artk-frida-hook` | Create Frida hook script | `frida-hook.md` |
| `artk-ios-analyze` | Analyze iOS application | `ios-analyze.md` |
| `artk-malware-analyze` | Analyze malware sample | `malware-analyze.md` |
| `artk-protocol-re` | Reverse engineer network protocol | `protocol-re.md` |
| `artk-reverse` | Reverse engineer | `reverse.md` |
| `artk-ssl-pinning-bypass` | Bypass SSL certificate pinning | `ssl-pinning-bypass.md` |
| `artk-unity-analyze` | Analyze Unity game client | `unity-analyze.md` |

