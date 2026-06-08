---
name: spec-research
description: Create a research.md for a feature. Documents the architectural decisions that shaped the plan — options considered, rationale, trade-offs — so future maintainers understand why the code looks the way it does.
user_invocable: true
args: spec-number
---

# Spec-Research

Create a `research.md` artifact — the optional but strongly recommended companion to plan.md. It documents the hard architectural choices so future maintainers (and future you) understand why the design looks the way it does.

## When to invoke

- After spec.md is approved, before or during plan.md authoring.
- When a decision has non-obvious rationale that would confuse future readers.
- When two or more reasonable approaches were genuinely considered.
- Syntax: `/spec-research <spec-number>`.

## What research.md is NOT

- Not a justification document (don't write it to convince skeptics after the fact).
- Not a requirements restatement (spec.md has the FRs).
- Not a design doc (plan.md has the blueprint).
- Not a historical narrative — write in present tense.

## Decision criteria: what deserves an entry?

Write an entry for each decision where:
1. Two or more options were genuinely viable.
2. The chosen option has a non-obvious cost the reader should understand.
3. The decision constrains a future choice.
4. A project constraint (a constitution principle) forced the choice.

Skip: library version choices, code style, naming, trivial routing.

## Workflow

### Step 1: Read the spec and plan

Extract the FRs, the architectural choices in plan.md, and any "Known risks / trade-offs" section.

### Step 2: Write each decision entry

```markdown
### Decision: [short label]

**Options considered:**
- **Option A** — [description]. Cost: [what you give up].
- **Option B** — [description]. Cost: [what you give up].

**Chosen:** Option A
**Rationale:** [the WHY — the constraint or precedent that governed]
**Trade-offs accepted:** [what the choice makes harder]
**Downstream constraint:** [optional — "this means future X must always Y"]
```

### Step 3: Generate

Call `generate_research(tenant_id, spec_number, decisions=(…))`. Writes `specs/<NNN>-<feature>/research.md`.

### Output format

```markdown
# Research [NNN] — [Feature Name]

## Architectural Decisions
[one entry per decision]

## Constraint log
| Constraint | How it shaped the design |
```
