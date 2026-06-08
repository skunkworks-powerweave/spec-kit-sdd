# Forking this into your product

There's no domain code to strip — you supply your constitution principles and (optionally) your audit storage.

## 1. Declare your constitution principles

The principle ids are the auditable list of "what every plan must honor." Pick stable ids and describe them in your generated constitution.

```python
from spec_kit_sdd import SpecKitSuite

suite = SpecKitSuite(constitution_principles=(
    "TENANT-ISOLATION",
    "NO-IRREVERSIBLE-MIGRATIONS",
    "VERBATIM-SIGNOFF-ON-RELEASE",
))
```

`generate_plan`'s Constitution Check text must reference at least one of these ids, or the plan is refused.

## 2. Point it at your repo

```python
from pathlib import Path
from spec_kit_sdd import SuiteDependencies

deps = SuiteDependencies(repo_root=Path("/path/to/your/repo"))
# Artifacts land under <repo_root>/specs/NNN-feature/ and <repo_root>/.specify/.
```

You can also override principles per call (e.g. a sub-team's stricter set):

```python
SuiteDependencies(repo_root=..., constitution_principles=("ARCH-7",))
```

## 3. Drive the chain

```python
spec = suite.generate_spec("t", "user-export",
    user_stories=("As a user I can export my data.",),
    independent_tests=("Hit the export endpoint; assert an archive is returned.",),
    dependencies=deps)

suite.generate_research("t", spec.spec_number, decisions=("Use streaming export",), dependencies=deps)
suite.generate_plan("t", spec.spec_number,
    constitution_check="Honors TENANT-ISOLATION: export query is tenant-scoped.",
    dependencies=deps)
suite.generate_contracts("t", spec.spec_number, invariants=("Export is read-only",), dependencies=deps)
suite.generate_tasks("t", spec.spec_number, tasks=("Add export endpoint",), dependencies=deps)
suite.generate_quickstart("t", spec.spec_number, dependencies=deps)

# Always branch on .state, not .outcome (outcome collapses to "Success" on refusal):
analysis = suite.analyze_spec_chain("t", spec.spec_number, dependencies=deps)
assert analysis.inconsistencies_found == 0
```

## 4. Wire your own audit storage (optional)

The bundled `SpecKitInvocationsPersistence` writes a transparent JSONL ledger by default — perfect for a CLI tool or single-writer service. For a real backend, inject a DB handle with a `connection()` context manager (the common `DBPersistence` shape: `conn.cursor()`, `cur.execute(sql, params)`, `cur.fetchone()/fetchall()`):

```python
from spec_kit_sdd import SpecKitInvocationsPersistence

audit = SpecKitInvocationsPersistence("tenant-A", db=my_db, table_name="my_spec_invocations")
audit._persist_spec_kit_invocation_db(
    operation="generate_plan", spec_number=12, artifact_kind="plan",
    gate_pass=True, constitution_check_pass=True, outcome="generated",
)
```

The shim degrades open: if `db` is `None` or the DB raises, it writes the workspace JSONL ledger and never crashes your flow. Read it back newest-first with `_read_recent_spec_kit_invocations_db(tenant_id, operation=..., spec_number=...)`.

## 5. Use it as an AI-agent backbone

Each generator maps 1:1 to a skill in [skills/](../skills/). Point your agent at those skills (or call the suite directly) and every feature it proposes is gated — the agent literally cannot emit a plan that skips your constitution check.

## What NOT to change

- The gate-precedes-render order, and the post-render self-verify step — together they're what makes an ungated artifact impossible.
- The refusal-as-result pattern — don't convert gate violations into swallowed exceptions; downstream consumers rely on the `state` discriminator and the `*_gate_active` flags.
- The structural absence of the bypass methods on `SpecKitSuiteService` — if you re-add one, you've reopened the door the moat closes.
- The audit shim's degrade-open property — a telemetry failure must never break artifact generation.
