---
name: spec-plan
description: Create a plan.md for a feature. Runs the Constitution Check gate, then produces an implementation blueprint with file paths, component designs, data flows, and build sequence.
user_invocable: true
args: spec-number
---

# Spec-Plan

Create a plan.md artifact — the second artifact in the chain, gated by the Constitution Check. It's the "how" that follows the spec's "what".

## When to invoke

- After spec.md is approved.
- When breaking a large feature into implementation phases.
- Syntax: `/spec-plan <spec-number>` (reads the existing spec.md).

## Workflow

### Step 1: Run the Constitution Check gate

Invoke `/spec-constitution` on the proposal. Write a Constitution Check paragraph that references at least one of the project's constitution principle ids. **`generate_plan` refuses to write the plan unless the Constitution Check text references at least one principle id** — this is the gate.

### Step 2: Read the spec

Read `specs/<NNN>-<feature>/spec.md`. Identify all user stories + Independent Tests, all FRs, and the scope boundaries.

### Step 3: Identify affected files

For each FR, list files to create (new), files to modify (existing, exact path), and files that must NOT be touched (scope guard). Verify paths exist before listing them.

### Step 4: Design the implementation sequence

Order work in phases (foundational → integration → test coverage). Mark dependencies explicitly.

### Step 5: Identify parallelizable work

Any two tasks with no shared file dependency can run in parallel. Mark them `[P]`.

### Step 6: Generate

Call `generate_plan(tenant_id, spec_number, constitution_check="…references a principle id…")`. The suite self-verifies the `## Constitution Check` header in the rendered body, then writes `specs/<NNN>-<feature>/plan.md`.

### Output format

```markdown
# Plan [NNN] — [Feature Name]

## Constitution Check
[references at least one principle id]

## Implementation Blueprint
### Phase: Foundational
Files to CREATE / MODIFY …
### Phase: Integration
### Phase: Test coverage

## Data flow
[prose or ASCII diagram]

## Decision log
| Decision | Options | Chosen | Rationale |

## Known risks / trade-offs
```
