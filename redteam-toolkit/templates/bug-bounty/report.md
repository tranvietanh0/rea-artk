# Bug Bounty Report — <Short Specific Title>

> Copy to `./engagements/<program>/reports/<slug>.md` and attach evidence files. Keep it short,
> factual and reproducible. Delete anything you did not observe.

## Summary

- **Program / asset:** `<program> — <host/API/app/version>`
- **Bug class:** `<business logic / race / BOLA / auth / ...>`
- **Affected endpoint / feature:** `<METHOD /path or screen>`
- **Actor / preconditions:** `<role, plan, tenant, auth state, required test accounts>`
- **One-sentence bug:** `<what invariant/boundary fails>`
- **Impact:** `<what an attacker gains, with concrete scope and preconditions>`

## Severity

- **Suggested severity:** `<critical/high/medium/low>` — `<one-sentence rationale>`
- **CVSS (only if program uses it):** `<vector and score>`
- **Confidence:** `<reproduced N times from fresh accounts with evidence attached>`

## Steps to reproduce

Use the minimum number of steps. Label accounts (`A`, `B`) and tenants explicitly.

1. Sign in as A (`<role/tenant/plan>`) and perform `<normal action>`.
2. Send the following request (raw headers/body; redact cookies/tokens if shown in the report,
   attach a full redacted copy separately):

```http
<METHOD /path HTTP/1.1>
Host: <host>
<relevant headers>

<relevant body>
```

3. Observe `<response/status/body field>` and `<server-side state change>`.
4. Repeat as B / send `<second request>`; show the cross-actor or repeated effect.

**Full evidence:** `<links to raw request/response files, HAR, redacted logic-harness report, race JSONL, screenshots/video>`

## Expected vs actual

- **Expected:** `<the business rule/invariant or authorization boundary that should hold>`
- **Actual:** `<what the server actually does, including state and duplicate effect>`

### Before / after state

| Item | Before | After | Evidence |
|---|---|---|---|
| `<balance/coupon/order/member count>` | `<value>` | `<value>` | `<file#section>` |
| `<victim/test account view>` | `<value>` | `<value>` | `<file#section>` |

For race conditions include the sequential baseline and the burst result, e.g.:

- Sequential second request: `409`, one effect.
- Simultaneous burst (`N=20`, `h1`): `5 × 200`, five effects; state shows `<value> → <value>`.
- Reproduced `<n>/<m>` attempts on `<date/time>`; raw output attached.

## Impact

Explain what an attacker can do with this, who is harmed, and the realistic worst case within
the demonstrated boundaries. Be precise; do not claim impacts that were not reproduced.

- **Financial/business impact:** `<e.g. duplicate credit, discount loss, unpaid order>`
- **Data/authority impact:** `<e.g. read tenant B invoice data, gain org admin>`
- **Scale/preconditions:** `<any authenticated user; victim has accepted invite; etc.>`
- **Not claimed:** `<anything out of scope or unproven>`

## Root cause

`<One paragraph: client-controlled price/state; missing server-side re-derivation; non-atomic
check-then-act; missing object/tenant/role check; stale state after revoke; parser disagreement;
missing signature/idempotency check; etc.>`

## Suggested remediation

1. `<Specific server-side fix, e.g. derive total from DB product prices and ignore client total.>`
2. `<Make check-and-write atomic: transaction/unique constraint/idempotency key/row lock.>`
3. `<Enforce contextual authorization on every object path/list/export/batch endpoint.>`
4. `<Invalidate tokens/links/sessions on revoke/expiry; validate callback signature/timestamp.>`
5. `<Add regression tests covering the invariant and concurrency case.>`

## References

- `<OWASP WSTG / API Top 10 / PortSwigger page / program policy>`
- `<Related disclosed report or changelog, if any>`

## Triage / AI-noise checklist (remove before submitting if you prefer)

- ☐ Title names bug class, feature and concrete impact (not "security issue").
- ☐ Summary and impact are in the first 10 lines; reviewer can understand it in 30 seconds.
- ☐ Every request/response/ID/timestamp is copied from actual evidence; nothing invented.
- ☐ Minimal repro from a fresh account; server-side state verified; duplicate search done.
- ☐ No out-of-scope asset, real user data, real funds or destructive action used.
- ☐ No filler, marketing language or unrequested speculative findings; one root cause per report.
- ☐ Tokens/cookies/personal data redacted; attachments included or clearly linked.

## Attachments

| File | What it shows |
|---|---|
| `<evidence/request-1.http>` | `<request/response before state>` |
| `<evidence/race-output.jsonl>` | `<raw race results>` |
| `<evidence/logic-report.json>` | `<redacted harness report: baseline, burst status counts, invariant/ledger findings>` |
| `<evidence/ledger-state.json>` | `<redacted wallet/audit/order state before and after>` |
| `<evidence/video.mp4>` | `<optional authz/race proof>` |
