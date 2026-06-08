# spec-kit-sdd

**Spec-driven development with the gates wired in, not bolted on.**

Most teams agree that a feature should have a spec before a plan, a plan before tasks, and a security review before it ships. Almost no team *enforces* it — the discipline lives in a wiki page and erodes the first time someone's in a hurry. This package turns that discipline into code: a small suite of artifact generators that **refuse** to produce an artifact that would skip a gate, and a read-only analyzer that surfaces drift across a feature's chain.

`SpecKitSuite` generates the full chain — `constitution → spec → plan → tasks → research → contracts → quickstart → threat-model → security-review → decision-record` — and three gates are structural:

1. **Independent Test gate** — `generate_spec` refuses unless *every* user story has a paired, non-empty Independent Test sentence; the generated body is then self-verified for the header before it's written.
2. **Constitution Check gate** — `generate_plan` refuses unless the Constitution Check text references at least one of your caller-supplied constitution principle ids.
3. **Migration reversibility gate** — `generate_tasks` refuses any referenced migration that doesn't declare `-- forward-only:` or `-- DOWN:`.

Plus: the security review and decision record refuse without a substantive (≥50-char) verbatim sign-off; the threat model / security review / decision record refuse without a source `spec.md`; and the ADR enforces a `proposed/accepted/superseded/deprecated` status state machine (no auto-supersede).

## The moat

Spec-driven development tooling that *generates* documents is common. Tooling where the generator is also the **gate** — where "you cannot write a plan that skips the constitution check" is a property of the code, not a code-review habit — is rare, because it requires the discipline to be encoded as refusal paths *and* self-verification of rendered output *and* a Protocol that structurally absents the bypass methods. The public `SpecKitSuiteService` Protocol declares 11 safe methods and omits 12 forbidden ones (`skip_constitution_check`, `bypass_spec_artifact_gates`, `force_artifact_without_independent_test`, …), so a type checker rejects any consumer that tries to bind a bypass. Fork this and your spec-kit chain is gated on day one — the artifacts are born consistent, and the analyzer keeps them that way. See [docs/MOAT.md](docs/MOAT.md).

## Install

```bash
pip install -e .          # stdlib only — zero third-party deps (Python 3.9+)
pip install -e ".[dev]"   # adds pytest for the test suite
```

## Quickstart

```python
from pathlib import Path
from spec_kit_sdd import SpecKitSuite, SuiteDependencies

suite = SpecKitSuite(constitution_principles=("P-1", "P-2", "P-3"))
deps = SuiteDependencies(repo_root=Path("."))   # artifacts written under ./specs/

spec = suite.generate_spec(
    "tenant-A", "user-export",
    user_stories=("As a user I can export my data.",),
    independent_tests=("Call export and verify an archive is returned.",),  # gate
    dependencies=deps,
)

suite.generate_plan("tenant-A", spec.spec_number)                       # -> ConstitutionCheckGateViolation
suite.generate_plan("tenant-A", spec.spec_number,                       # -> PlanGenerated
                    constitution_check="Honors P-1: no cross-tenant reads.",
                    dependencies=deps)

analysis = suite.analyze_spec_chain("tenant-A", spec.spec_number, dependencies=deps)
print(analysis.artifacts_present, analysis.inconsistencies_found)
```

A full runnable demo (every gate firing + the analyzer) is in [examples/minimal/quickstart.py](examples/minimal/quickstart.py).

## What's inside

- `SpecKitSuite` — the 10 generators + 1 analyzer, with the gate stack inline. Each result is a frozen dataclass carrying a `state`, an `outcome`, a 5-section `reasoning` chain, and per-gate observability flags.
- `SpecKitSuiteService` — the runtime-checkable Protocol contract (12 forbidden bypass methods structurally absent).
- `SpecKitInvocationsPersistence` — an optional, degrade-open audit shim: records one row per invocation (which artifact, which gates passed) to a tenant-scoped table when a DB handle is injected, or a workspace JSONL ledger otherwise. Table and ledger paths are caller-configurable.

The operator-facing skills (one per generator + analyzer) are in [skills/](skills/) — `spec-constitution`, `spec-specify`, `spec-plan`, `spec-tasks`, `spec-analyze`, `spec-research`, `spec-contracts`, `spec-quickstart`, `spec-threat-model`, `spec-security-review`, `spec-decision-record`.

## License

MIT — see [LICENSE](LICENSE).
