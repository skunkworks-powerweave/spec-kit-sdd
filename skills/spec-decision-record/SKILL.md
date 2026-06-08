---
name: spec-decision-record
description: Create an ADR (Architecture Decision Record) for a feature using Michael Nygard's canonical template. Produces Title, Status (proposed/accepted/superseded/deprecated), Context, Decision, Consequences, and Related ADRs, plus a verbatim Sign-off.
user_invocable: true
args: spec-number decision-title
---

# Spec-Decision-Record

Create a decision record (ADR — Architecture Decision Record) under an existing feature spec. It captures WHY a choice was made, WHAT alternatives were considered, and WHAT consequences flow from it, following the Michael Nygard ADR template (https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions).

## When to invoke

- AFTER `spec.md` is approved AND a meaningful architectural decision needs to be captured (technology choice, partitioning strategy, deferral or supersession of an earlier design).
- AS A NEW RECORD on every status transition — `proposed → accepted`, `accepted → superseded`, `accepted → deprecated`. **Auto-supersede is forbidden.**
- WHEN a later ADR supersedes an earlier one — capture the new ADR with `decision_status=superseded` and forward-link the replacement in `related_records`. The original keeps its history; supersession is a new record, never an in-place edit.
- Syntax: `/spec-decision-record <spec-number> <decision-title-kebab-case>` — reads `specs/<NNN>-<feature>/spec.md`, writes `specs/<NNN>-<feature>/decisions/NNN-<title>.md` (per-feature decision numbers auto-assigned sequentially).

## Canonical structure reference

The Nygard ADR template has 5 mandatory sections plus 1 optional cross-link section:

| # | Section | Required | Purpose |
|---|---|---|---|
| 1 | Title | yes | "ADR NNN — <decision title>" |
| 2 | Status | yes | proposed / accepted / superseded / deprecated |
| 3 | Context | yes | Forces driving the decision; constraints; environment |
| 4 | Decision | yes | The actual decision — concrete enough to act on |
| 5 | Consequences | yes | What becomes easier / harder / neutral |
| 6 | Related ADRs | optional | Forward + backward references (esp. for supersession chains) |

Consequences MUST capture at least one entry across positive / negative / neutral.

## Workflow

### Step 1: Read the parent spec
Confirm spec.md exists with at least one user story. If not, fix it first via `/spec-specify`.

### Step 2: Determine status
Ask which status the ADR carries. The generator REFUSES any value outside `proposed / accepted / superseded / deprecated`. To mark something superseded, walk this skill again for a NEW record — never mutate the original.

### Step 3: Walk the Context section
What forces are in play? What constraints bind us? What's the environment? What alternatives were considered (name them; the option table belongs in research.md)?

### Step 4: Capture the Decision
Concrete enough to act on, stated in active voice, citable from code.

### Step 5: Walk the Consequences section
For each bucket (positive / negative / neutral) capture at least one entry. If a bucket is genuinely empty, write "N/A" rather than leaving it blank.

### Step 6: Link related records (optional)
Cross-reference: Supersedes / Superseded by / Related, with relative paths.

### Step 7: Capture the verbatim sign-off
The decision owner's actual sentence committing to the decision (≥50 chars, decision-specific) + the owner + the date. The generator REFUSES without it.

### Step 8: Generate
Call `generate_decision_record(tenant_id, spec_number, decision_title, decision_status="…", consequences_positive=(…), verbatim_signoff="…", decision_owner="…")`. The decision number is auto-assigned (scans the `decisions/` subdir for the highest NNN, assigns NNN+1). Writes `specs/<NNN>-<feature>/decisions/<NNN>-<title>.md`.

## Discipline rules (non-negotiable)

1. **Status MUST be one of `proposed` / `accepted` / `superseded` / `deprecated`.**
2. **The Consequences section MUST be populated** — walk all 3 buckets; "N/A" is acceptable but must be explicit.
3. **Verbatim sign-off is REQUIRED** (≥50 chars) — the generator refuses without it.
4. **Decision title is a kebab-case slug** — used as both the heading and the filename.
5. **The ADR is a record, not an action** — implementation flows through `/spec-plan`.
6. **Auto-supersede is FORBIDDEN** — supersession is a new record; the `decisions/` subdir is an immutable append-only ledger.

## Forbidden actions (absent from the skill flow)

- **bypass_adr_status_state_machine** — cannot auto-supersede; walk a new record.
- **skip_consequences_capture** — every ADR walks the Consequences section.
- **auto_apply_decision_without_signoff** — the decision is read-only; implementation flows through `/spec-plan`.

## Relationship to /spec-threat-model + /spec-security-review

| Skill | Stage | Question | Framework |
|---|---|---|---|
| `/spec-threat-model` | pre-impl | "What could go wrong?" | STRIDE |
| `/spec-security-review` | post-impl | "Did we close every gap?" | OWASP ASVS |
| `/spec-decision-record` | any stage | "Why did we choose this?" | Michael Nygard ADR |

A mature spec chain often carries all three.
