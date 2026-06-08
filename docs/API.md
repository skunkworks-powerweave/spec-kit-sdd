# API reference

```python
from spec_kit_sdd import (
    SpecKitSuite, SpecKitSuiteService, SuiteDependencies,
    DEFAULT_CONSTITUTION_PRINCIPLES,
    VALID_OPERATIONS, VALID_ARTIFACT_KINDS, FORBIDDEN_OUTPUT_KINDS,
    SpecKitInvocationsPersistence,
    ConstitutionCheckGateViolation, IndependentTestGateViolation,
    MigrationReversibilityGateViolation, InvalidSuiteInput,
)
```

## `SpecKitSuite(*, constitution_principles=None)`

The concrete suite. `constitution_principles` is your tuple of principle ids (defaults to `DEFAULT_CONSTITUTION_PRINCIPLES == ("P-1", "P-2", "P-3")`). Implements `SpecKitSuiteService` (a runtime-checkable Protocol).

Common keyword on every method: `dependencies: SuiteDependencies | None` (repo root + per-call principle override). Generators that write also accept `dry_run: bool = False` and `trace_id: str | None = None`.

### Result shape (all methods)

Every method returns a frozen dataclass with at least:

- `state` — the precise discriminator (e.g. `"SpecGenerated"`, `"IndependentTestGateViolation"`, `"InvalidSuiteInput"`). **Branch on this.**
- `outcome` — equals `state` for success states; collapses to `"Success"` for refusal states.
- `artifact_kind`, `artifact_path`, `event_id`, `tenant_id`, `trace_id`.
- `reasoning` — a 5-key dict (`claim`/`grounds`/`warrant`/`qualifier`/`rebuttal`).
- per-gate flags: `constitution_check_gate_active`, `independent_test_gate_active`, `migration_reversibility_gate_active`, `chain_completeness_invariant_active`, `skip_gate_refusal_active` (a flag flips to `False` when its gate fires).

### Generators + analyzer

| Method | Gate(s) | Success `state` | Writes |
|--------|---------|-----------------|--------|
| `generate_constitution(tenant_id)` | — | `ConstitutionGenerated` | `.specify/memory/constitution.md` |
| `generate_spec(tenant_id, feature_name, *, user_stories, independent_tests)` | Independent Test (one per story) + self-verify | `SpecGenerated` | `specs/NNN-<feature>/spec.md` |
| `generate_plan(tenant_id, spec_number, *, constitution_check)` | Constitution Check references ≥1 principle + self-verify | `PlanGenerated` | `…/plan.md` |
| `generate_tasks(tenant_id, spec_number, *, tasks, referenced_migrations)` | Migration reversibility per referenced migration | `TasksGenerated` | `…/tasks.md` |
| `generate_research(tenant_id, spec_number, *, decisions)` | — | `ResearchGenerated` | `…/research.md` |
| `generate_contracts(tenant_id, spec_number, *, invariants)` | — | `ContractsGenerated` | `…/contracts/README.md` |
| `generate_quickstart(tenant_id, spec_number, *, adversarial_step)` | — | `QuickstartGenerated` | `…/quickstart.md` |
| `generate_threat_model(tenant_id, spec_number, *, feature_name, stride_walked_completely, residual_risk_count)` | source `spec.md` exists | `ThreatModelGenerated` | `…/threat-model.md` |
| `generate_security_review(tenant_id, spec_number, *, verbatim_signoff, reviewer_function, checklist_walked_completely, open_finding_count)` | source `spec.md` + verbatim ≥50 chars + reviewer | `SecurityReviewGenerated` | `…/security-review.md` |
| `generate_decision_record(tenant_id, spec_number, decision_title, *, decision_status, context, decision, consequences_*, related_records, verbatim_signoff, decision_owner)` | source `spec.md` + status ∈ enum + verbatim ≥50 chars + owner | `DecisionRecordGenerated` | `…/decisions/NNN-<title>.md` (auto-numbered) |
| `analyze_spec_chain(tenant_id, spec_number)` | — (read-only) | `SpecChainAnalyzed` | nothing |

`analyze_spec_chain` returns `artifacts_present`, `artifacts_missing`, `inconsistencies_found`, and `inconsistency_summary` across 3 axes: spec has an Independent Test section, plan has a Constitution Check section, and `spec.md`+`plan.md`+`tasks.md` are all present (chain completeness).

`generate_tasks` accepts each migration as either a `(path, raw_sql)` tuple or a repo-relative path string (read from disk). A missing file or one lacking a reversibility marker yields `state="MigrationReversibilityGateViolation"`.

## `SuiteDependencies`

Frozen dataclass. Fields: `repo_root: Path | None`, `constitution_principles: tuple | None`, `filesystem`, `metrics_emitter`, `now` (last three reserved).

## Vocabularies

- `VALID_OPERATIONS` — frozenset of the 11 operation names.
- `VALID_ARTIFACT_KINDS` — frozenset of the artifact kinds the suite emits.
- `FORBIDDEN_OUTPUT_KINDS` — empty frozenset by default (extension goes through review).
- `DEFAULT_CONSTITUTION_PRINCIPLES` — `("P-1", "P-2", "P-3")`.

## Exceptions

`ConstitutionCheckGateViolation`, `IndependentTestGateViolation`, `MigrationReversibilityGateViolation`, `InvalidSuiteInput`. The generators return refusal *results* (not raises) by default; these types exist for callers who prefer to gate explicitly.

## `SpecKitInvocationsPersistence(tenant_id, db=None, *, trace_id=None, logger=None, table_name="spec_kit_invocations", workspace_dir=None, ledger_name="spec_kit_invocations.jsonl")`

Degrade-open audit shim.

- `_persist_spec_kit_invocation_db(*, operation, spec_number=None, artifact_kind, artifact_path=None, gate_pass=True, constitution_check_pass=True, independent_test_present=True, migration_reversibility_declared=True, duration_ms=None, outcome, invocation_payload=None, result_payload=None, processing_errors=None, trace_id=None) -> str | None` — writes one row. Coerces invalid `outcome`/`operation`/`artifact_kind`/negative `spec_number`/`duration_ms` (logged into `processing_errors`). Stamps a `reasoning` chain + a 4-dim `provenance_tags` block. Returns a DB id, a `ws-<uuid>` fallback id, or `None` on catastrophic write failure. Never raises.
- `_read_recent_spec_kit_invocations_db(tenant_id, *, limit=10, operation=None, spec_number=None) -> list[dict]` — newest-first, tenant-filtered, optional `operation`/`spec_number` filters. Routes to the tier-3 table (under `SET LOCAL app.current_tenant_id`) when a `db` is wired; else reads the JSONL ledger.

Enum constants are also importable from `spec_kit_sdd.persistence`: `VALID_OUTCOMES` (`generated`/`gate_failed`/`failed`/`deferred`/`partial`), `VALID_OPERATIONS`, `VALID_ARTIFACT_KINDS`.
