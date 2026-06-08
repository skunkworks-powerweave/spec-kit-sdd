---
name: spec-threat-model
description: Create a threat-model.md for a feature using STRIDE-style adversarial analysis. Produces a STRIDE matrix (user-story x threat category), mitigations per threat, residual risks, and RACI ownership.
user_invocable: true
args: spec-number [feature-name]
---

# Spec-Threat-Model

Create a threat-model.md for an existing feature spec. The threat model is the adversarial companion to spec.md: where spec.md says "what should happen," threat-model.md says "what could go wrong and how we close it."

## When to invoke

- After `spec.md` is approved and the feature touches: auth, isolation, privileged capabilities, public endpoints, the file system, network egress, or any persisted user-controlled input.
- Before `plan.md` if the threat surface is non-trivial (the plan should already know the mitigations).
- Syntax: `/spec-threat-model <spec-number> [feature-name]` — reads `specs/<NNN>-<feature>/spec.md` and writes `threat-model.md`. The generator REFUSES if no source spec.md exists.

## Canonical structure reference

This skill follows STRIDE — the canonical Microsoft threat-modeling framework cited by OWASP at https://owasp.org/www-community/Threat_Modeling. The six categories map to six security properties:

| STRIDE | Threat | Violated property |
|---|---|---|
| **S** | Spoofing | Authentication |
| **T** | Tampering | Integrity |
| **R** | Repudiation | Non-repudiation |
| **I** | Information Disclosure | Confidentiality |
| **D** | Denial of Service | Availability |
| **E** | Elevation of Privilege | Authorization |

Every user story is walked through all six categories. Empty cells are valid only with an explicit "Not applicable — [one-line warrant]."

## Workflow

### Step 1: Read the spec

Confirm spec.md exists, has at least one user story, and has an Independent Test section per story. If it lacks these, stop and fix the spec first via `/spec-specify`.

### Step 2: Gather adversarial context

Ask: who could attack this? what's the highest-value asset it touches? what's the blast radius if a threat fires? are there existing safety invariants covering part of it?

### Step 3: Build the STRIDE matrix per user story

For each cell: a concrete threat description, likelihood (low/medium/high), impact, the mitigation (cite a file path + function), and the residual risk.

### Step 4: Compile mitigation strategies

Dedupe cell-level mitigations into per-category strategies. For each, declare the defense layer(s) and the implementation status (shipped / proposed / deferred).

### Step 5: Surface residual risks

Each residual risk MUST carry a rebuttal: "If this fires, the failure mode is X; the operator detects it via Y; the recovery is Z."

### Step 6: Assign RACI ownership

For each threat category: Responsible / Accountable / Consulted / Informed.

### Step 7: Generate

Call `generate_threat_model(tenant_id, spec_number, residual_risk_count=N)`. Writes `specs/<NNN>-<feature>/threat-model.md`.

## Discipline rules (non-negotiable)

1. **Every user story gets a row in the STRIDE matrix.** No exceptions.
2. **No empty cells without a warrant.**
3. **Mitigations cite file paths** — "use input validation" is not a mitigation; `module.py:_validate_path` is.
4. **Residual risks have detection + recovery.**
5. **The threat model is a record, not an action** — it proposes; it never edits code. Mitigations flow through `/spec-plan` → implementation.

## Forbidden actions (absent from the skill flow)

- **bypass_stride_walk** — skipping a category without "Not applicable + warrant" is forbidden.
- **skip_residual_risks** — residual risks must be enumerated even when mitigations look airtight.
- **auto_apply_mitigation** — this skill proposes; it never edits code or migrations.
