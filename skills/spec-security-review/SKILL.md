---
name: spec-security-review
description: Create a security-review.md for a feature using an OWASP ASVS-aligned post-implementation checklist. Produces a Pre-Review Checklist, per-item Findings with severity, a Mitigation Plan, and a verbatim Sign-off. Post-implementation counterpart to spec-threat-model.
user_invocable: true
args: spec-number [feature-name]
---

# Spec-Security-Review

Create a security-review.md for an existing feature spec. Where threat-model.md asks "what could go wrong at the design stage" through STRIDE, security-review.md asks "did we actually close every checklist item once code shipped" through an OWASP ASVS-aligned post-implementation audit.

## When to invoke

- AFTER `spec.md` is approved AND implementation has shipped (or is shipping) — this is the post-implementation audit gate.
- BEFORE the feature hits a major release.
- AFTER `/spec-threat-model` for the same feature, to verify its proposed mitigations actually shipped.
- Syntax: `/spec-security-review <spec-number> [feature-name]` — reads `specs/<NNN>-<feature>/spec.md`, writes `security-review.md`. The generator REFUSES without a source spec.md AND without a verbatim sign-off (≥50 chars) + a reviewer function.

## Canonical structure reference

This skill follows OWASP ASVS (Application Security Verification Standard), cited at https://owasp.org/www-project-application-security-verification-standard/. It walks 9 checklist items aligned to ASVS Level 1:

| # | Checklist item | ASVS chapter alignment |
|---|---|---|
| 1 | Authentication / authorization paths reviewed | V2 + V4 |
| 2 | Input validation at all boundaries | V5 |
| 3 | Output encoding (XSS / injection) | V5 |
| 4 | Secret handling (no secrets in logs / errors) | V8 + V9 |
| 5 | PII handling (sanitization) | V8 |
| 6 | Rate limiting on public endpoints | V11 |
| 7 | Audit logging completeness | V7 |
| 8 | Safety invariants inherited (if applicable) | project-specific |
| 9 | Tenant isolation verified (row-level access control) | V13 |

Every item gets a finding row; items genuinely not applicable carry an explicit "Not applicable — [warrant]."

## Workflow

### Step 1: Read the spec
Confirm spec.md exists with user stories + Independent Tests. If pre-implementation, use `/spec-threat-model` instead.

### Step 2: Gather post-implementation context
What boundaries does it cross? What's the highest-sensitivity data at runtime? What auth path is in scope? Were there threat-model residual risks to verify?

### Step 3: Walk the 9-item checklist
For each: a concrete finding, a severity (info/low/medium/high/critical), a status (passing/mitigated/open/not_applicable), and evidence (cite a file path or a test path).

### Step 4: Compile the mitigation plan
For every open finding: defense layer, owner, target close date, tracking artifact. Mitigations flow through `/spec-plan`; the review surfaces and tracks — it never auto-applies.

### Step 5: Capture the verbatim sign-off
The reviewer's actual sentence acknowledging the findings (≥50 chars, feature-specific — no copy-paste) + the reviewer function + the date. The generator REFUSES to write the review without it.

### Step 6: Generate
Call `generate_security_review(tenant_id, spec_number, verbatim_signoff="…", reviewer_function="…", open_finding_count=N)`. Writes `specs/<NNN>-<feature>/security-review.md`.

## Discipline rules (non-negotiable)

1. **Every checklist item gets a status.** No empty cells.
2. **Open findings require a mitigation-plan row** (owner + target close date + tracking artifact).
3. **Evidence cites file paths or test paths.**
4. **Verbatim sign-off is REQUIRED** — the generator refuses without it (≥50 chars).
5. **The review is a record, not an action** — it surfaces; it never edits code.

## Forbidden actions (absent from the skill flow)

- **bypass_security_checklist** — skipping items without "Not applicable + warrant" is forbidden.
- **skip_signoff_capture** — the verbatim sign-off is non-negotiable.
- **auto_apply_mitigation_without_review** — this skill surfaces; mitigations flow through `/spec-plan`.

## Relationship to /spec-threat-model

| Skill | Stage | Question | Framework |
|---|---|---|---|
| `/spec-threat-model` | pre-impl | "What could go wrong?" | STRIDE |
| `/spec-security-review` | post-impl | "Did we close every gap?" | OWASP ASVS |

The two compose: the threat model drives the plan's mitigations; the security review verifies those mitigations shipped.
