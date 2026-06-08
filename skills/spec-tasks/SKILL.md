---
name: spec-tasks
description: Create a tasks.md from an approved plan.md. Applies [P] parallelization markers, [USx] user-story tags, and stage checkpoints. Verifies migration reversibility before writing.
user_invocable: true
args: spec-number
---

# Spec-Tasks

Convert an approved plan.md into a tasks.md — the implementation-ready decomposition with parallelization markers, user-story traceability, and stage checkpoints.

## When to invoke

- After plan.md is approved.
- To track implementation progress against the spec.
- Syntax: `/spec-tasks <spec-number>` (reads `specs/<NNN>-<feature>/plan.md`).

## Discipline rules (non-negotiable)

1. **Every task has a `[USx]` tag** linking back to the user story it fulfills. If you can't link it, the task is infrastructure — mark `[INFRA]`.
2. **`[P]` marks parallelizable tasks** — two tasks are parallel if no shared write-target exists between them.
3. **Checkpoints** — explicit pass/fail gates between stages.
4. **File paths are specific** — not "write tests" but "write `tests/test_<feature>.py`".
5. **Migrations declare reversibility** — any referenced migration MUST carry `-- forward-only:` or `-- DOWN:`. The generator REFUSES a tasks file that references a migration lacking the marker (`state="MigrationReversibilityGateViolation"`).

## Workflow

### Step 1: Read plan.md

Extract phases, files, and parallel groups.

### Step 2: Decompose into atomic tasks

Each task = one file × one operation (create / modify). If a task touches more than one file, split it.

### Step 3: Apply [P] and [USx] markers

Two tasks are parallel if they touch different files. Each task maps to a user story (`[US1]`, `[US2]`, …) or `[INFRA]`.

### Step 4: List referenced migrations

For each migration the plan introduces, supply it to the generator as `(path, raw_sql)` or a repo-relative path. The gate verifies each one declares a reversibility marker before the tasks file is written.

### Step 5: Generate

Call `generate_tasks(tenant_id, spec_number, tasks=(…), referenced_migrations=(…))`.

### Output format

```markdown
# Tasks [NNN] — [Feature Name]

## Stage 1: Foundation
- [P] [US1] T001: Create `path/to/module.py` — [what]
- [P] [INFRA] T002: Write `db/migrations/NNN_table.sql` — declares `-- forward-only:`

## CHECKPOINT: Stage 1 complete when [conditions]

## Stage 2: Integration
- [US1] Modify `…` — [what]
```
