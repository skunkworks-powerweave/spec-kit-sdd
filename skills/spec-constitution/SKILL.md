---
name: spec-constitution
description: Check a proposed plan or feature against the project constitution (.specify/memory/constitution.md). Returns pass/fail with the specific principle violations listed.
user_invocable: true
args: [plan-or-proposal]
---

# Spec-Constitution Check

Constitution Check gate for the project. Run this before approving any plan.md or before starting a new feature. It checks the proposal against the principles in `.specify/memory/constitution.md`.

## When to invoke

- Before accepting a plan.md (the `/spec-plan` output).
- When proposing a new data table, interface, or config change.
- Before any change to a safety invariant.

## Workflow

### Step 1: Read the constitution

Read `.specify/memory/constitution.md` — every principle and its description. (If it doesn't exist yet, generate it first with the constitution generator using your project's principle ids.)

### Step 2: Identify what the proposal touches

Extract from the plan/proposal:
- Which data tables are created or modified?
- Which modules are touched?
- Does it add or modify a privileged capability?
- Does it mutate an append-only log or shared state?

### Step 3: Check each principle

For each principle, determine:
- **PASS** — the proposal doesn't touch this surface, or explicitly addresses compliance.
- **FAIL** — the proposal touches this surface and does NOT include a compliance mechanism.
- **REVIEW** — the proposal touches this surface; compliance is possible but the plan is silent on it.

### Step 4: Output

```
CONSTITUTION CHECK
==================
Proposal: [title]

Principles:
  [P-1]: PASS / FAIL / REVIEW — [explanation]
  [P-2]: PASS / FAIL / REVIEW — [explanation]
  ...

VERDICT: PASS / FAIL / REVIEW REQUIRED
[If FAIL: list blocking issues that must be resolved before plan approval]
[If REVIEW: list items needing clarification before approval]
```

## Notes

- The principle ids are project-specific and supplied to the generator at construction time. A plan's Constitution Check text must reference at least one of them, or `generate_plan` refuses to write the plan.
- A `REVIEW` verdict is not an approval — it is a request for the plan to state its compliance mechanism explicitly.
