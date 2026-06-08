---
name: spec-analyze
description: Cross-artifact consistency check for a feature's spec chain. Verifies spec.md → plan.md → tasks.md → contracts/ are internally consistent and that implementation matches spec claims.
user_invocable: true
args: spec-number
---

# Spec-Analyze

Cross-artifact consistency check. Run after the artifacts exist (spec → plan → tasks → contracts) or after implementation. Surfaces drift between what was specified and what was built. Read-only.

## When to invoke

- After the artifacts are written, before implementation begins.
- After implementation, as a retrospective gate.
- When a review surfaces a discrepancy ("the code does X but the spec says Y").
- Syntax: `/spec-analyze <spec-number>`.

## Consistency axes

The suite's `analyze_spec_chain` checks three axes mechanically:

1. **Independent Test present** — spec.md must contain an Independent Test section.
2. **Constitution Check present** — plan.md must contain a Constitution Check section.
3. **Chain completeness** — `spec.md` + `plan.md` + `tasks.md` must all exist.

When walking a full review by hand, extend with:

### Spec → Plan coherence
Every FR in spec.md appears in at least one plan.md entry; every user story is referenced by at least one plan task.

### Plan → Tasks coherence
Every file in plan.md appears as a task; every task carries a `[USx]` or `[INFRA]` tag.

### Tasks → Implementation coherence
For every completed task, the referenced file exists and the described operation is present (verify with a file search / grep — don't guess).

### Contracts → Implementation coherence
Every interface in `contracts/README.md` matches the actual signature / route / schema.

### Independent Test coverage
Every Independent Test in spec.md has a corresponding test function.

## Workflow

1. Call `analyze_spec_chain(tenant_id, spec_number)` for the mechanical axes.
2. Read the artifacts and build a cross-reference matrix (present in spec / plan / tasks / test exists / code present).
3. Classify each finding: Coherent / Drift / Missing / Pending / Partial.

## Severity rules

- **Missing** or **Drift** = block closure. Either fix the code or update the spec scope with explicit justification.
- **Pending** = not a blocker, but tasks.md must carry the pending marker.
- **Partial** = flag for review; do not mark the task complete.

A clean run (all coherent / pending) produces `VERDICT: PASS — ready for closure`.
