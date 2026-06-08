---
name: spec-quickstart
description: Generate a quickstart.md for a feature — a 3-step "zero to working" guide that doubles as a smoke test. Surfaces integration failures that unit tests miss. Always includes an adversarial scenario.
user_invocable: true
args: spec-number
---

# Spec-Quickstart

Generate a `quickstart.md`. It has two jobs: get a new engineer or operator from zero to working in minutes, and surface integration failures — things that pass unit tests but break end-to-end.

## When to invoke

- After integration tasks are complete — when the feature is wired end-to-end.
- When a feature has a non-obvious setup or a gotcha every user will hit.
- When a feature has an adversarial safety property that must be verified after deploy.
- Syntax: `/spec-quickstart <spec-number>`.

## The 3-step structure (non-negotiable)

1. **Setup** — what to configure, what env vars to set, what migrations to run. No code changes — just environment.
2. **Happy path** — the minimal call that proves the feature works end-to-end. Copy-pasteable. Output observable without reading source.
3. **Adversarial scenario** — one thing that MUST fail if the safety invariant is working. This is the spec's Independent Test in executable form.

Step 3 is never optional. If the feature has no safety invariant, it doesn't need a quickstart — it needs better design.

## Workflow

### Step 1: Read spec.md

Extract all Independent Tests (these become the adversarial steps) and any invariants the feature must hold.

### Step 2: Name the gotcha

Every real feature has one non-obvious setup failure (missing env load, empty cache on cold start, partial migration). Name it explicitly in the Setup step's "Common failure" callout.

### Step 3: Write the adversarial scenario

The adversarial step must be copy-pasteable (a shell command or a call — not "do X in your IDE"), produce an observable failure (a non-zero exit, an error response, a clearly wrong value), and verify the invariant holds — not just that the feature works.

### Step 4: Generate

Call `generate_quickstart(tenant_id, spec_number, adversarial_step="…")`. Writes `specs/<NNN>-<feature>/quickstart.md`.

### Output format

```markdown
# Quickstart [NNN] — [Feature Name]

## Step 1: Setup
[environment conditions]
Common failure: [the one gotcha every user hits]

## Step 2: Happy path
[minimum viable call] -> [expected output]

## Step 3: Adversarial scenario — [invariant name]
Invariant: [one sentence].
[copy-pasteable adversarial call] -> [output proving the invariant holds]

## Rollback
[how to undo this feature]
```

## Relationship to Independent Tests

The adversarial scenario is the runtime form of the spec's Independent Test. `/spec-analyze` checks that the *test file* covers it; the quickstart checks that the *deployed system* covers it. Both are needed.
