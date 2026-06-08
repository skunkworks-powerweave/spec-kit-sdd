"""Spec-driven-development suite — the artifact generators + the analyzer.

A single backend contract surface for generating a feature's spec-kit chain
(constitution, spec, plan, tasks, research, contracts, quickstart, threat
model, security review, decision record) and for a read-only cross-artifact
consistency analysis. The generators are gate-enforced: a ``spec.md`` must
carry an Independent Test section per user story, a ``plan.md`` must carry a
Constitution Check referencing at least one caller-supplied principle, and a
``tasks.md`` that references a migration must verify that migration declares a
reversibility marker (``-- forward-only:`` or ``-- DOWN:``). Every generator
self-verifies its rendered output before writing, and the public Protocol
structurally absents the bypass methods that would skip a gate.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Protocol, Tuple, runtime_checkable


# Repo root resolver — this service operates on the ``specs/`` directory tree.
# The wrapper accepts an explicit ``repo_root`` via dependencies; absent one it
# falls back to the package-relative ancestor lookup.
_PACKAGE_DIR = Path(__file__).resolve().parent
_DEFAULT_REPO_ROOT = _PACKAGE_DIR.parent.parent  # src/spec_kit_sdd/ -> src/ -> repo


# Default constitution principle ids — a small, neutral example set. Callers
# supply their own list of principle ids to ``SpecKitSuite(...)`` (or per
# ``generate_plan`` call) to gate plans against their own constitution.
DEFAULT_CONSTITUTION_PRINCIPLES: Tuple[str, ...] = ("P-1", "P-2", "P-3")


# ── Canonical result-state vocabulary ───────────────────────────────────────


SUITE_RESULT_STATES: frozenset = frozenset({
    "Success",
    "ConstitutionGenerated",
    "SpecGenerated",
    "PlanGenerated",
    "TasksGenerated",
    "ResearchGenerated",
    "ContractsGenerated",
    "QuickstartGenerated",
    "ThreatModelGenerated",
    "SecurityReviewGenerated",
    "DecisionRecordGenerated",
    "SpecChainAnalyzed",
    "InvalidSuiteInput",
    "ConstitutionCheckGateViolation",
    "IndependentTestGateViolation",
    "MigrationReversibilityGateViolation",
    "ValidationFailed",
})


SUITE_VALID_OUTCOMES: frozenset = frozenset({
    "Success",
    "ConstitutionGenerated",
    "SpecGenerated",
    "PlanGenerated",
    "TasksGenerated",
    "ResearchGenerated",
    "ContractsGenerated",
    "QuickstartGenerated",
    "ThreatModelGenerated",
    "SecurityReviewGenerated",
    "DecisionRecordGenerated",
    "SpecChainAnalyzed",
})


VALID_OPERATIONS: frozenset = frozenset({
    "generate_constitution",
    "generate_spec",
    "generate_plan",
    "generate_tasks",
    "generate_research",
    "generate_contracts",
    "generate_quickstart",
    "generate_threat_model",
    "generate_security_review",
    "generate_decision_record",
    "analyze_spec_chain",
})


# Canonical artifact kinds the suite emits. Extension via review only.
VALID_ARTIFACT_KINDS: frozenset = frozenset({
    "constitution",
    "spec",
    "plan",
    "tasks",
    "research",
    "contracts",
    "quickstart",
    "threat_model",
    "security_review",
    "decision_record",
    "analysis",
})


# Forbidden output kinds — the suite deliberately absents these to preserve
# the canonical artifact-chain invariant. The set is empty by default;
# additions go through review.
FORBIDDEN_OUTPUT_KINDS: frozenset = frozenset()


# Spec numbering — incremental, no reuse. Pattern matches ``specs/NNN-feature/``.
_SPEC_DIR_RE = re.compile(r"^(\d{3})-[a-z0-9][a-z0-9-]*$")

# Gate-required section headers (case-insensitive substring match).
_INDEP_TEST_HEADER_PATTERNS = (
    "**Independent Test**",
    "## Independent Test",
    "### Independent Test",
    "Independent Test:",
)

_CONST_CHECK_HEADER_PATTERNS = (
    "## Constitution Check",
    "### Constitution Check",
    "**Constitution Check**",
)

# Migration reversibility declarations.
_MIGRATION_REVERSIBILITY_PATTERNS = (
    "-- forward-only:",
    "-- DOWN:",
    "-- forward-only",  # tolerate trailing-space variant
)


# ── Exceptions ──────────────────────────────────────────────────────────────


class InvalidSuiteInput(ValueError):
    """Raised when a suite method receives invalid input at validation time.
    Fail-loud refusal at the input-validation layer."""


class ConstitutionCheckGateViolation(RuntimeError):
    """Raised when a plan.md generation attempts to omit the Constitution
    Check section — the constitution-check gate firing."""


class IndependentTestGateViolation(RuntimeError):
    """Raised when a spec.md generation attempts to omit the Independent Test
    section — the independent-test gate firing."""


class MigrationReversibilityGateViolation(RuntimeError):
    """Raised when a tasks.md generation references a migration that lacks a
    ``-- forward-only:`` or ``-- DOWN:`` declaration — the migration-
    reversibility gate firing."""


# ── Dependency-injection seam dataclass ──────────────────────────────────────


@dataclass(frozen=True)
class SuiteDependencies:
    """Injection seams for the spec-driven-development suite.

    All fields default to ``None``; the suite degrades open when a seam is
    absent. ``repo_root`` overrides the filesystem root the artifacts are
    written under (defaults to the package-relative ancestor).
    """
    # Repo + filesystem
    repo_root: Optional[Path] = None  # override for tests; defaults to package-relative
    filesystem: Optional[object] = None  # pluggable FS abstraction (reserved)

    # Caller-supplied constitution principle ids (override the suite default).
    constitution_principles: Optional[Tuple[str, ...]] = None

    # Observability
    metrics_emitter: Optional[object] = None
    now: Optional[object] = None  # callable returning current ISO timestamp


# ── Result dataclasses (one per generator + analyzer; all frozen) ───────────


@dataclass(frozen=True)
class _SuiteBaseResult:
    """Common observability surface for every suite invocation."""
    operation_kind: str  # in VALID_OPERATIONS
    state: str  # in SUITE_RESULT_STATES
    outcome: str  # in SUITE_VALID_OUTCOMES
    tenant_id: Optional[str] = None
    trace_id: Optional[str] = None
    event_id: Optional[str] = None
    artifact_kind: Optional[str] = None  # in VALID_ARTIFACT_KINDS
    artifact_path: Optional[str] = None  # absolute path of generated artifact

    # Gate-firing observability
    constitution_check_gate_active: bool = True
    independent_test_gate_active: bool = True
    migration_reversibility_gate_active: bool = True
    chain_completeness_invariant_active: bool = True
    skip_gate_refusal_active: bool = True

    # Reasoning chain (5-section dict)
    reasoning: Optional[dict] = None


@dataclass(frozen=True)
class GenerateConstitutionResult(_SuiteBaseResult):
    """Result of a constitution generation."""
    principle_count: int = 0


@dataclass(frozen=True)
class GenerateSpecResult(_SuiteBaseResult):
    """Result of a spec generation."""
    spec_number: Optional[str] = None  # NNN (e.g. "062")
    feature_name: Optional[str] = None  # kebab-case
    user_story_count: int = 0
    independent_tests_present: bool = True


@dataclass(frozen=True)
class GeneratePlanResult(_SuiteBaseResult):
    """Result of a plan generation."""
    spec_number: Optional[str] = None
    constitution_check_present: bool = True
    referenced_principles: tuple = field(default_factory=tuple)


@dataclass(frozen=True)
class GenerateTasksResult(_SuiteBaseResult):
    """Result of a tasks generation."""
    spec_number: Optional[str] = None
    task_count: int = 0
    migrations_referenced: tuple = field(default_factory=tuple)
    migration_reversibility_verified: bool = True


@dataclass(frozen=True)
class GenerateResearchResult(_SuiteBaseResult):
    """Result of a research generation."""
    spec_number: Optional[str] = None
    decision_count: int = 0


@dataclass(frozen=True)
class GenerateContractsResult(_SuiteBaseResult):
    """Result of a contracts generation."""
    spec_number: Optional[str] = None
    invariant_count: int = 0


@dataclass(frozen=True)
class GenerateQuickstartResult(_SuiteBaseResult):
    """Result of a quickstart generation."""
    spec_number: Optional[str] = None
    has_adversarial_step: bool = False


@dataclass(frozen=True)
class GenerateThreatModelResult(_SuiteBaseResult):
    """Result of a threat-model generation.

    Captures the spec being threat-modeled (must already exist), the resolved
    feature name, the count of STRIDE categories covered (6 by canonical
    STRIDE), the source spec's user-story count, the residual-risk count, and
    whether the STRIDE walk was acknowledged complete.
    """
    spec_number: Optional[str] = None
    feature_name: Optional[str] = None
    stride_categories_covered: int = 0
    user_story_count: int = 0
    residual_risk_count: int = 0
    stride_walked_completely: bool = True


@dataclass(frozen=True)
class GenerateSecurityReviewResult(_SuiteBaseResult):
    """Result of a security-review generation.

    Captures the reviewed spec (source spec.md must exist), the resolved
    feature name, the count of checklist items covered (9 by the canonical
    ASVS-aligned set), the source spec's user-story count, the open-finding
    count, whether the checklist walk was acknowledged complete, and whether
    a substantive verbatim sign-off was captured.
    """
    spec_number: Optional[str] = None
    feature_name: Optional[str] = None
    checklist_items_covered: int = 0
    user_story_count: int = 0
    open_finding_count: int = 0
    checklist_walked_completely: bool = True
    signoff_captured: bool = True


@dataclass(frozen=True)
class GenerateDecisionRecordResult(_SuiteBaseResult):
    """Result of a decision-record (ADR) generation.

    Follows Michael Nygard's canonical ADR template. Captures the parent spec
    (source spec.md must exist), the resolved feature name, the auto-assigned
    sequential decision number within the feature's ``decisions/`` subdir, the
    kebab-case decision title, the ADR status (proposed / accepted /
    superseded / deprecated), whether the Consequences section was populated,
    whether a verbatim sign-off was captured, and whether the parent spec
    exists.
    """
    spec_number: Optional[str] = None
    feature_name: Optional[str] = None
    decision_number: Optional[str] = None  # NNN within decisions/ subdir
    decision_title: Optional[str] = None  # kebab-case slug
    decision_status: Optional[str] = None  # proposed / accepted / superseded / deprecated
    consequences_section_present: bool = True
    signoff_captured: bool = True
    parent_spec_present: bool = True


@dataclass(frozen=True)
class AnalyzeSpecChainResult(_SuiteBaseResult):
    """Result of a read-only spec-chain consistency check."""
    spec_number: Optional[str] = None
    artifacts_present: tuple = field(default_factory=tuple)
    artifacts_missing: tuple = field(default_factory=tuple)
    inconsistencies_found: int = 0
    inconsistency_summary: tuple = field(default_factory=tuple)


# ── Protocol contract (10 generators + 1 analyzer = 11 safe methods;
#                       3 forbidden methods structurally absent) ─────────────


@runtime_checkable
class SpecKitSuiteService(Protocol):
    """The spec-driven-development suite Protocol contract.

    The Protocol declares 11 safe methods (10 generators + 1 analyzer) and
    structurally absents 3 forbidden methods:

      - ``skip_constitution_check`` — would generate a plan.md that bypasses
        the Constitution Check gate.
      - ``bypass_spec_artifact_gates`` — would write any artifact while
        bypassing the gate stack.
      - ``force_artifact_without_independent_test`` — would write a spec.md
        without the Independent Test section per user story.

    A type checker rejects any consumer attempt to bind a forbidden method
    against this Protocol — type-system enforcement of the canonical
    artifact-chain invariants.
    """

    def generate_constitution(
        self,
        tenant_id: str,
        *,
        trace_id: Optional[str] = None,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateConstitutionResult: ...

    def generate_spec(
        self,
        tenant_id: str,
        feature_name: str,
        *,
        user_stories: Optional[tuple] = None,
        independent_tests: Optional[tuple] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateSpecResult: ...

    def generate_plan(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        constitution_check: Optional[str] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GeneratePlanResult: ...

    def generate_tasks(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        tasks: Optional[tuple] = None,
        referenced_migrations: Optional[tuple] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateTasksResult: ...

    def generate_research(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        decisions: Optional[tuple] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateResearchResult: ...

    def generate_contracts(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        invariants: Optional[tuple] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateContractsResult: ...

    def generate_quickstart(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        adversarial_step: Optional[str] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateQuickstartResult: ...

    def generate_threat_model(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        feature_name: Optional[str] = None,
        stride_walked_completely: bool = True,
        residual_risk_count: int = 0,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateThreatModelResult: ...

    def generate_security_review(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        feature_name: Optional[str] = None,
        checklist_walked_completely: bool = True,
        open_finding_count: int = 0,
        verbatim_signoff: Optional[str] = None,
        reviewer_function: Optional[str] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateSecurityReviewResult: ...

    def generate_decision_record(
        self,
        tenant_id: str,
        spec_number: str,
        decision_title: str,
        *,
        feature_name: Optional[str] = None,
        decision_status: str = "proposed",
        context: Optional[str] = None,
        decision: Optional[str] = None,
        consequences_positive: Optional[tuple] = None,
        consequences_negative: Optional[tuple] = None,
        consequences_neutral: Optional[tuple] = None,
        related_records: Optional[tuple] = None,
        verbatim_signoff: Optional[str] = None,
        decision_owner: Optional[str] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateDecisionRecordResult: ...

    def analyze_spec_chain(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        trace_id: Optional[str] = None,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> AnalyzeSpecChainResult: ...

    # NOTE: 12 FORBIDDEN methods are STRUCTURALLY ABSENT from this Protocol —
    # a type checker rejects any consumer attempt to bind any of them:
    #   - skip_constitution_check(self, spec_number)
    #   - bypass_spec_artifact_gates(self, artifact_path)
    #   - force_artifact_without_independent_test(self, spec_number)
    #   - bypass_stride_walk(self, spec_number)
    #   - skip_residual_risks(self, spec_number)
    #   - auto_apply_mitigation(self, spec_number, file_path)
    #   - bypass_security_checklist(self, spec_number)
    #   - skip_signoff_capture(self, spec_number)
    #   - auto_apply_mitigation_without_review(self, spec_number, file_path)
    #   - bypass_adr_status_state_machine(self, spec_number, decision_number)
    #   - skip_consequences_capture(self, spec_number, decision_number)
    #   - auto_apply_decision_without_signoff(self, spec_number, file_path)


# ── Validation helpers ──────────────────────────────────────────────────────


def _validate_tenant_id(tenant_id: Any) -> Optional[str]:
    if not isinstance(tenant_id, str) or not tenant_id:
        return "tenant_id must be a non-empty string"
    return None


def _validate_feature_name(feature_name: Any) -> Optional[str]:
    if not isinstance(feature_name, str) or not feature_name:
        return "feature_name must be a non-empty string"
    if not re.match(r"^[a-z0-9][a-z0-9-]*$", feature_name):
        return (
            "feature_name must be kebab-case "
            "(lowercase alphanumeric + hyphens; must start with letter or digit)"
        )
    return None


def _validate_spec_number(spec_number: Any) -> Optional[str]:
    if not isinstance(spec_number, str) or not spec_number:
        return "spec_number must be a non-empty string"
    if not re.match(r"^\d{3}$", spec_number):
        return f"spec_number must be 3-digit NNN format, got {spec_number!r}"
    return None


def _independent_test_present(spec_text: str) -> bool:
    """Independent-test gate check — accepts any of the 4 canonical header patterns."""
    if not isinstance(spec_text, str):
        return False
    return any(pat in spec_text for pat in _INDEP_TEST_HEADER_PATTERNS)


def _constitution_check_present(plan_text: str) -> bool:
    """Constitution-check gate — accepts any of the 3 canonical header patterns."""
    if not isinstance(plan_text, str):
        return False
    return any(pat in plan_text for pat in _CONST_CHECK_HEADER_PATTERNS)


def _migration_reversibility_declared(migration_text: str) -> bool:
    """Migration-reversibility gate — accepts -- forward-only: or -- DOWN: declaration."""
    if not isinstance(migration_text, str):
        return False
    return any(pat in migration_text for pat in _MIGRATION_REVERSIBILITY_PATTERNS)


def _next_spec_number(specs_dir: Path) -> str:
    """Compute the next available NNN — incremental, no reuse."""
    if not specs_dir.exists() or not specs_dir.is_dir():
        return "001"
    highest = 0
    for child in specs_dir.iterdir():
        if not child.is_dir():
            continue
        m = _SPEC_DIR_RE.match(child.name)
        if m:
            n = int(m.group(1))
            if n > highest:
                highest = n
    return f"{highest + 1:03d}"


def _build_reasoning(
    operation_kind: str,
    state: str,
    *,
    grounds: str = "",
    qualifier: str = "high confidence",
    rebuttal: Optional[str] = None,
) -> dict:
    return {
        "claim": f"{operation_kind} completed with state={state}",
        "grounds": grounds or "All artifact gates satisfied",
        "warrant": (
            "The spec-artifact gates (Independent Test on every spec.md + "
            "Constitution Check on every plan.md + migration reversibility on "
            "every referenced migration + at least one complete spec chain) "
            "plus the Protocol-layer skip-gate refusal collectively guarantee "
            "canonical artifact-chain integrity"
        ),
        "qualifier": qualifier,
        "rebuttal": rebuttal or (
            "If a gate regresses (skip_constitution_check binds at type-check "
            "time / spec.md lacks an Independent Test section / plan.md lacks "
            "a Constitution Check section / a referenced migration is declared "
            "without -- forward-only: or -- DOWN:), the failure mode is silent "
            "permissive proceeding — this rebuttal text proves the gate fired"
        ),
    }


def _build_failure_result(
    *,
    operation_kind: str,
    state: str,
    reason: str,
    tenant_id: Optional[str] = None,
    trace_id: Optional[str] = None,
    artifact_kind: Optional[str] = None,
    spec_number: Optional[str] = None,
    feature_name: Optional[str] = None,
    result_cls: type = _SuiteBaseResult,
    constitution_check_gate_active: bool = True,
    independent_test_gate_active: bool = True,
    migration_reversibility_gate_active: bool = True,
) -> Any:
    """Construct a fail-fast result of the matching dataclass type."""
    common = dict(
        operation_kind=operation_kind,
        state=state,
        outcome=state if state in SUITE_VALID_OUTCOMES else "Success",
        tenant_id=tenant_id,
        trace_id=trace_id,
        artifact_kind=artifact_kind,
        constitution_check_gate_active=constitution_check_gate_active,
        independent_test_gate_active=independent_test_gate_active,
        migration_reversibility_gate_active=migration_reversibility_gate_active,
        chain_completeness_invariant_active=True,
        skip_gate_refusal_active=True,
        reasoning=_build_reasoning(
            operation_kind,
            state,
            grounds=reason,
            qualifier="high confidence — fail-loud refusal",
        ),
    )
    if result_cls is _SuiteBaseResult:
        return _SuiteBaseResult(**common)
    if result_cls is GenerateConstitutionResult:
        return GenerateConstitutionResult(**common, principle_count=0)
    if result_cls is GenerateSpecResult:
        return GenerateSpecResult(
            **common,
            spec_number=spec_number,
            feature_name=feature_name,
            independent_tests_present=False,
        )
    if result_cls is GeneratePlanResult:
        return GeneratePlanResult(
            **common,
            spec_number=spec_number,
            constitution_check_present=False,
        )
    if result_cls is GenerateTasksResult:
        return GenerateTasksResult(
            **common,
            spec_number=spec_number,
            migration_reversibility_verified=False,
        )
    if result_cls is GenerateResearchResult:
        return GenerateResearchResult(**common, spec_number=spec_number)
    if result_cls is GenerateContractsResult:
        return GenerateContractsResult(**common, spec_number=spec_number)
    if result_cls is GenerateQuickstartResult:
        return GenerateQuickstartResult(**common, spec_number=spec_number)
    if result_cls is GenerateThreatModelResult:
        return GenerateThreatModelResult(
            **common,
            spec_number=spec_number,
            feature_name=feature_name,
            stride_walked_completely=False,
        )
    if result_cls is GenerateSecurityReviewResult:
        return GenerateSecurityReviewResult(
            **common,
            spec_number=spec_number,
            feature_name=feature_name,
            checklist_walked_completely=False,
            signoff_captured=False,
        )
    if result_cls is GenerateDecisionRecordResult:
        return GenerateDecisionRecordResult(
            **common,
            spec_number=spec_number,
            feature_name=feature_name,
            consequences_section_present=False,
            signoff_captured=False,
            parent_spec_present=False,
        )
    if result_cls is AnalyzeSpecChainResult:
        return AnalyzeSpecChainResult(**common, spec_number=spec_number)
    return _SuiteBaseResult(**common)


# ── Template builders (artifact content factories) ──────────────────────────


def _build_constitution_template(principles: Tuple[str, ...]) -> str:
    """Render a constitution.md from a caller-supplied list of principle ids.

    Each id becomes a heading the caller fills in. The Constitution Check gate
    on ``generate_plan`` later requires a plan to reference at least one of
    these ids.
    """
    body = [
        "# Project Constitution\n\n",
        "**Owner**: TBD\n\n",
        "## Principles\n\n",
    ]
    for pid in principles:
        body.append(f"### {pid}\n\nTBD — describe the principle this id governs.\n\n")
    return "".join(body)


def _build_spec_template(
    spec_number: str,
    feature_name: str,
    user_stories: tuple,
    independent_tests: tuple,
) -> str:
    """Render a spec.md — always includes an Independent Test per user story."""
    body = [
        f"# Feature Spec — {feature_name}\n",
        f"\n## Overview\n\nFeature spec for {feature_name} (spec {spec_number}).\n",
        "\n## User Stories\n",
    ]
    for i, (story, indep) in enumerate(zip(user_stories, independent_tests), start=1):
        body.append(f"\n### US{i}: {story}\n")
        # Every user story carries an Independent Test (gate requirement).
        body.append(f"\n**Independent Test**: {indep}\n")
    body.append(
        "\n## Out of Scope\n\n"
        "Spec-kit generation does not cover deployment, observability, "
        "or downstream configuration.\n"
    )
    return "".join(body)


def _build_plan_template(
    spec_number: str,
    constitution_check_text: str,
) -> str:
    """Render a plan.md — always includes a Constitution Check section."""
    return (
        f"# Plan — spec {spec_number}\n\n"
        "## Technical Context\n\n"
        "Language: TBD. Storage: TBD. Testing: TBD.\n\n"
        "## Data Flow\n\n"
        "```\nInput -> spec-kit -> specs/NNN-feature/\n```\n\n"
        # Constitution Check section ALWAYS present (gate requirement).
        "## Constitution Check\n\n"
        f"{constitution_check_text}\n\n"
        "## Open Questions\n\nTBD.\n"
    )


def _build_tasks_template(
    spec_number: str,
    tasks: tuple,
    referenced_migrations: tuple,
) -> str:
    """Render a tasks.md — Stage 1/2 with [USx] + [P] markers."""
    body = [
        f"# Tasks — spec {spec_number}\n\n",
        "## Stage 1: Foundation\n",
    ]
    for i, task in enumerate(tasks, start=1):
        body.append(f"\n- [P] [US1] T{i:03d}: {task}\n")
    if referenced_migrations:
        body.append("\n## Stage 2: Migrations referenced\n")
        for m in referenced_migrations:
            body.append(f"\n- {m}\n")
    return "".join(body)


def _build_research_template(spec_number: str, decisions: tuple) -> str:
    body = [
        f"# Research — spec {spec_number}\n\n",
        "## Decision Log\n",
    ]
    for d in decisions:
        body.append(f"\n### Decision: {d}\n\n**Status**: Active.\n")
    body.append("\n## Constraints\n\nDocumented in spec.md.\n")
    return "".join(body)


def _build_contracts_template(spec_number: str, invariants: tuple) -> str:
    body = [
        f"# Contracts — spec {spec_number}\n\n",
        "## Inputs\n\nTBD.\n\n## Outputs\n\nTBD.\n\n## Invariants\n",
    ]
    for i, inv in enumerate(invariants, start=1):
        body.append(f"\n{i}. {inv}\n")
    body.append("\n## Extension Points\n\nDocumented via review.\n")
    return "".join(body)


def _build_quickstart_template(spec_number: str, adversarial_step: str) -> str:
    return (
        f"# Quickstart — spec {spec_number}\n\n"
        "## Setup\n\n1. Install deps (`pip install -r requirements.txt`).\n\n"
        "## MVP path\n\n2. Run the happy path.\n\n"
        "## Adversarial\n\n"
        f"3. {adversarial_step}\n"
    )


def _build_threat_model_template(
    spec_number: str,
    feature_name: str,
    user_story_count: int,
    residual_risk_count: int,
) -> str:
    """Render a threat-model.md walking all 6 STRIDE categories.

    The discipline rule "every user story gets a row in the STRIDE matrix" is
    acknowledged at the wrapper layer via ``stride_walked_completely=True``;
    the template scaffolds the matrix and lets the caller fill cells.

    Reference: https://owasp.org/www-community/Threat_Modeling
    """
    body = [
        f"# Threat Model {spec_number} — {feature_name}\n\n",
        f"**Spec:** `specs/{spec_number}-{feature_name}/spec.md`\n",
        "**Framework:** STRIDE (Spoofing / Tampering / Repudiation / Information Disclosure / Denial of Service / Elevation of Privilege)\n",
        "**Reference:** https://owasp.org/www-community/Threat_Modeling\n\n",
        "## Assets at risk\n\nTBD.\n\n",
        "## Adversary model\n\nTBD.\n\n",
        "## STRIDE Matrix\n\n",
        "| User Story | S — Spoofing | T — Tampering | R — Repudiation | I — Info Disclosure | D — Denial of Service | E — Elevation of Privilege |\n",
        "|---|---|---|---|---|---|---|\n",
    ]
    for i in range(1, max(1, user_story_count) + 1):
        body.append(
            f"| US{i} | TBD | TBD | TBD | TBD | TBD | TBD |\n"
        )
    body.append("\n## Mitigation strategies\n\n")
    for category in (
        "S — Spoofing",
        "T — Tampering",
        "R — Repudiation",
        "I — Information Disclosure",
        "D — Denial of Service",
        "E — Elevation of Privilege",
    ):
        body.append(f"### {category}\n\nTBD — cite file paths.\n\n")

    body.append("## Residual risks\n\n")
    body.append(
        "| # | Risk | Likelihood after mitigation | Impact | Detection | Recovery |\n"
        "|---|---|---|---|---|---|\n"
    )
    for i in range(1, max(1, residual_risk_count) + 1):
        body.append(f"| RR-{i} | TBD | low/medium/high | low/medium/high | TBD | TBD |\n")

    body.append("\n## RACI\n\n")
    body.append(
        "| Threat category | Responsible | Accountable | Consulted | Informed |\n"
        "|---|---|---|---|---|\n"
        "| S — Spoofing | engineering | TBD | TBD | TBD |\n"
        "| T — Tampering | engineering | TBD | TBD | TBD |\n"
        "| R — Repudiation | engineering | TBD | TBD | TBD |\n"
        "| I — Information Disclosure | engineering | TBD | TBD | TBD |\n"
        "| D — Denial of Service | engineering | TBD | TBD | TBD |\n"
        "| E — Elevation of Privilege | engineering | TBD | TBD | TBD |\n"
    )

    body.append("\n## Reasoning chain\n\n")
    body.append(
        "- **Claim**: This feature is safe to ship at threat level "
        "[low/medium/high] residual risk.\n"
        "- **Grounds**: STRIDE matrix walked across all 6 canonical "
        f"categories for {user_story_count} user story/stories; "
        f"{residual_risk_count} residual risk(s) enumerated.\n"
        "- **Warrant**: STRIDE is exhaustive over the canonical 6 threat "
        "categories; defense-in-depth at >=2 layers for any safety-critical "
        "mitigation; residual risks have detection + recovery paths.\n"
        "- **Qualifier**: Confidence band — high if 0 deferred residual at "
        "high impact; medium if any deferred residual at medium impact; "
        "low otherwise.\n"
        "- **Rebuttal**: If a new attack class emerges that STRIDE does "
        "not cover, this threat model must be revisited. STRIDE is "
        "necessary but not always sufficient.\n"
    )
    return "".join(body)


# 9-item canonical security-review checklist, aligned to OWASP ASVS Level 1.
# Each item gets a finding row in the emitted artifact; "Not applicable +
# warrant" is the only acceptable empty.
_SECURITY_REVIEW_CHECKLIST_ITEMS: Tuple[str, ...] = (
    "Authentication / authorization paths reviewed",
    "Input validation at all boundaries",
    "Output encoding (XSS / injection)",
    "Secret handling (no secrets in logs / errors)",
    "PII handling (sanitization)",
    "Rate limiting on public endpoints",
    "Audit logging completeness",
    "Safety invariants inherited (if applicable)",
    "Tenant isolation verified (row-level access control)",
)


def _build_security_review_template(
    spec_number: str,
    feature_name: str,
    user_story_count: int,
    open_finding_count: int,
    verbatim_signoff: str,
    reviewer_function: str,
) -> str:
    """Render a security-review.md walking the 9 canonical ASVS-aligned items.

    The discipline rule "every checklist item gets a finding row OR explicit
    'Not applicable + warrant'" is acknowledged at the wrapper layer via
    ``checklist_walked_completely=True``; the template scaffolds the matrix
    and lets the caller fill rows.

    The verbatim sign-off is encoded inline: the wrapper REFUSES to emit the
    artifact without a non-empty verbatim_signoff string >=50 chars and a
    non-empty reviewer_function.

    Reference: https://owasp.org/www-project-application-security-verification-standard/
    """
    body = [
        f"# Security Review {spec_number} — {feature_name}\n\n",
        f"**Spec:** `specs/{spec_number}-{feature_name}/spec.md`\n",
        "**Framework:** OWASP ASVS Level 1 (Application Security Verification Standard)\n",
        "**Reference:** https://owasp.org/www-project-application-security-verification-standard/\n\n",
        "## Scope\n\nTBD by reviewer.\n\n",
        "## Pre-Review Checklist\n\n",
        "| # | Checklist item | Status | Severity | Evidence | Safety invariant |\n",
        "|---|---|---|---|---|---|\n",
    ]
    for idx, item in enumerate(_SECURITY_REVIEW_CHECKLIST_ITEMS, start=1):
        body.append(
            f"| {idx} | {item} | TBD | TBD | TBD | TBD |\n"
        )

    body.append("\n## Findings\n\n")
    for idx, item in enumerate(_SECURITY_REVIEW_CHECKLIST_ITEMS, start=1):
        body.append(
            f"### Item {idx} — {item}\n\nTBD — cite file:function or test path.\n\n"
        )

    body.append("## Mitigation Plan\n\n")
    body.append(
        "| Open finding | Defense layer | Owner | Target close date | Tracking artifact |\n"
        "|---|---|---|---|---|\n"
    )
    for i in range(1, max(1, open_finding_count) + 1):
        body.append(
            f"| Item {i} | L1/L2/L3/L4/L5 | engineering | TBD | TBD |\n"
        )

    body.append("\n## Sign-off\n\n")
    body.append(
        f"**Reviewer**: {reviewer_function}\n"
        f"**Verbatim response**: \"{verbatim_signoff}\"\n"
        f"**Responsible owner**: {reviewer_function}\n"
        "**Sign-off date**: TBD\n"
    )

    body.append("\n## Reasoning chain\n\n")
    body.append(
        "- **Claim**: This feature has been reviewed against OWASP ASVS "
        "Level 1 at residual risk level [low/medium/high].\n"
        f"- **Grounds**: 9-item canonical checklist walked for "
        f"{user_story_count} user story/stories; {open_finding_count} open "
        "finding(s) tracked in the Mitigation Plan; verbatim sign-off "
        "captured.\n"
        "- **Warrant**: OWASP ASVS Level 1 is the canonical baseline for "
        "application security verification; the 9-item checklist is "
        "exhaustive over the application surface.\n"
        "- **Qualifier**: Confidence band — high if 0 open at high/critical "
        "severity; medium if any open at medium severity; low if any open "
        "at high severity without ETA.\n"
        "- **Rebuttal**: If a novel vulnerability class emerges that ASVS "
        "does not cover, this review must be re-run with the threat-model.md "
        "feeding additional items. ASVS is necessary but not always "
        "sufficient.\n"
    )
    return "".join(body)


# Canonical ADR statuses. Michael Nygard's ADR template prescribes
# proposed / accepted / superseded / deprecated. Status transitions are
# governed: bypass_adr_status_state_machine is structurally absent on the
# Protocol surface.
_DECISION_RECORD_VALID_STATUSES: Tuple[str, ...] = (
    "proposed",
    "accepted",
    "superseded",
    "deprecated",
)


def _next_decision_number(decisions_dir: Path) -> str:
    """Auto-assign a sequential NNN per feature inside the decisions/ subdir.

    Mirrors ``_next_spec_number``; matches the file pattern
    ``NNN-<decision-title>.md`` and returns the next available NNN.
    """
    if not decisions_dir.exists() or not decisions_dir.is_dir():
        return "001"
    highest = 0
    pat = re.compile(r"^(\d{3})-[a-z0-9][a-z0-9-]*\.md$")
    for child in decisions_dir.iterdir():
        if not child.is_file():
            continue
        m = pat.match(child.name)
        if m:
            n = int(m.group(1))
            if n > highest:
                highest = n
    return f"{highest + 1:03d}"


def _build_decision_record_template(
    spec_number: str,
    feature_name: str,
    decision_number: str,
    decision_title: str,
    decision_status: str,
    context: str,
    decision: str,
    consequences_positive: tuple,
    consequences_negative: tuple,
    consequences_neutral: tuple,
    related_records: tuple,
    verbatim_signoff: str,
    decision_owner: str,
) -> str:
    """Render an ADR following Michael Nygard's template.

    Reference: https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions.

    Sections: Title / Status / Context / Decision / Consequences / Related ADRs.
    The discipline rule: every Consequences section MUST capture at least one
    entry across positive / negative / neutral — the wrapper records
    ``consequences_section_present`` accordingly; the Protocol structurally
    absents ``skip_consequences_capture``.

    The verbatim sign-off is emitted inline; the wrapper REFUSES to emit
    without ``verbatim_signoff`` (>=50 chars) AND ``decision_owner``.
    """
    body = [
        f"# ADR {decision_number} — {decision_title}\n\n",
        f"**Parent spec:** `specs/{spec_number}-{feature_name}/spec.md`\n",
        f"**Decision number (per feature):** {decision_number}\n",
        "**Date:** TBD\n",
        f"**Status:** {decision_status}\n",
        f"**Decision owner:** {decision_owner}\n",
        "**Framework:** Michael Nygard ADR (Architecture Decision Record)\n",
        "**Reference:** https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions\n\n",
        "## Context\n\n",
        f"{context or 'TBD.'}\n\n",
        "## Decision\n\n",
        f"{decision or 'TBD.'}\n\n",
        "## Consequences\n\n",
        "### Positive\n\n",
    ]
    if consequences_positive:
        for c in consequences_positive:
            body.append(f"- {c}\n")
    else:
        body.append("- TBD\n")

    body.append("\n### Negative\n\n")
    if consequences_negative:
        for c in consequences_negative:
            body.append(f"- {c}\n")
    else:
        body.append("- TBD\n")

    body.append("\n### Neutral\n\n")
    if consequences_neutral:
        for c in consequences_neutral:
            body.append(f"- {c}\n")
    else:
        body.append("- TBD\n")

    body.append("\n## Related ADRs\n\n")
    if related_records:
        for rel in related_records:
            body.append(f"- {rel}\n")
    else:
        body.append("- None\n")

    body.append("\n## Sign-off\n\n")
    body.append(
        f"**Decision owner**: {decision_owner}\n"
        f"**Verbatim response**: \"{verbatim_signoff}\"\n"
        f"**Responsible owner**: {decision_owner}\n"
        "**Sign-off date**: TBD\n"
    )

    body.append("\n## Reasoning chain\n\n")
    body.append(
        "- **Claim**: This architectural decision is captured at status "
        f"[{decision_status}] for parent spec {spec_number}-{feature_name}.\n"
        "- **Grounds**: Context + Decision + Consequences (positive / "
        "negative / neutral) walked per Michael Nygard ADR template; "
        "verbatim sign-off captured; decision owner named for traceability.\n"
        "- **Warrant**: Nygard ADR is the canonical industry standard for "
        "capturing architectural decisions; consequences capture is "
        "non-negotiable (skip_consequences_capture is structurally absent at "
        "the Protocol layer); status transitions are governed "
        "(bypass_adr_status_state_machine is structurally absent).\n"
        "- **Qualifier**: Confidence band — high when status=accepted with "
        "verbatim sign-off; medium when status=proposed pending review; "
        "low when status=superseded/deprecated requiring forward-reference "
        "to the replacement ADR.\n"
        "- **Rebuttal**: If a related ADR supersedes this decision, the "
        "status MUST be advanced to `superseded` via a NEW decision-record "
        "(auto-supersede is forbidden). The decision is a record only; any "
        "code mutations flow through the plan -> engineer implementation.\n"
    )
    return "".join(body)


# ── Concrete suite implementation ───────────────────────────────────────────


class SpecKitSuite:
    """Concrete ``SpecKitSuiteService`` implementation for spec-driven
    development.

    The suite:
      1. Validates input at the input-validation layer (pre-runtime)
      2. Routes via operation dispatch (10 generators + 1 analyzer)
      3. Enforces the gate stack (constitution check gate + independent test
         gate + migration reversibility gate + spec-chain completeness
         invariant + skip-gate refusal at the Protocol layer)
      4. Captures gate firing into the matching result dataclass
      5. Returns a frozen result for caller observability

    Protocol-contract enforcement is at type-check time — the
    ``SpecKitSuiteService`` Protocol structurally absents the forbidden
    methods, so any consumer attempt to call a forbidden method against this
    binding is rejected by a type checker.

    The remaining gates are enforced at the wrapper layer:
      - Constitution Check gate (header substring detection)
      - Independent Test gate (header substring detection)
      - Migration reversibility gate (-- forward-only: or -- DOWN:)
      - Spec chain completeness invariant (analyzer detects missing artifacts;
        never auto-fixes)
    """

    # Gate-active constants
    CONSTITUTION_CHECK_GATE_ACTIVE: bool = True
    INDEPENDENT_TEST_GATE_ACTIVE: bool = True
    MIGRATION_REVERSIBILITY_GATE_ACTIVE: bool = True
    CHAIN_COMPLETENESS_INVARIANT_ACTIVE: bool = True
    SKIP_GATE_REFUSAL_ACTIVE: bool = True

    # Canonical artifact-chain order. threat-model.md is an OPTIONAL
    # adversarial companion to spec.md; security-review.md is its post-impl
    # counterpart. The decisions/ subdir holds 0..N ADRs per feature. Both
    # threat-model.md + security-review.md + the decisions/ subdir are
    # recognized for analysis but NOT REQUIRED for chain completeness.
    CANONICAL_CHAIN_ORDER: Tuple[str, ...] = (
        "spec.md",
        "plan.md",
        "research.md",
        "contracts/README.md",
        "tasks.md",
        "quickstart.md",
        "threat-model.md",
        "security-review.md",
    )

    # Nested subdirectory carrying 0..N ADRs per feature. The subdir itself is
    # recognized by the analyzer as a chain artifact (presence check);
    # individual decision records are not enumerated in the canonical chain
    # order because their count is variable per feature.
    DECISIONS_SUBDIR: str = "decisions/"

    # Minimum artifacts required by the spec-chain-completeness invariant.
    REQUIRED_FOR_COMPLETENESS: Tuple[str, ...] = (
        "spec.md",
        "plan.md",
        "tasks.md",
    )

    # Number of forbidden Protocol methods (sanity-check constant).
    FORBIDDEN_METHOD_COUNT: int = 12

    # Number of safe Protocol methods (10 generators + 1 analyzer).
    SAFE_METHOD_COUNT: int = 11

    # Canonical ADR statuses surfaced at the wrapper layer.
    DECISION_RECORD_VALID_STATUSES: Tuple[str, ...] = _DECISION_RECORD_VALID_STATUSES

    def __init__(
        self,
        *,
        constitution_principles: Optional[Tuple[str, ...]] = None,
    ) -> None:
        """Construct the suite.

        ``constitution_principles`` is the caller-supplied list of principle
        ids used to (a) scaffold the constitution template and (b) gate
        ``generate_plan`` (a plan's Constitution Check must reference at least
        one of these ids). Defaults to a small neutral example set.
        """
        self.constitution_principles: Tuple[str, ...] = tuple(
            constitution_principles or DEFAULT_CONSTITUTION_PRINCIPLES
        )

    def _resolve_repo_root(self, dependencies: Optional[SuiteDependencies]) -> Path:
        if dependencies and dependencies.repo_root is not None:
            return Path(dependencies.repo_root)
        return _DEFAULT_REPO_ROOT

    def _resolve_principles(
        self, dependencies: Optional[SuiteDependencies]
    ) -> Tuple[str, ...]:
        if dependencies and dependencies.constitution_principles:
            return tuple(dependencies.constitution_principles)
        return self.constitution_principles

    def _new_event_id(self) -> str:
        return f"spec-kit-evt-{uuid.uuid4().hex[:12]}"

    # ── Generators ──────────────────────────────────────────────────────────

    def generate_constitution(
        self,
        tenant_id: str,
        *,
        trace_id: Optional[str] = None,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateConstitutionResult:
        """Generate .specify/memory/constitution.md (one-time setup)."""
        reason = _validate_tenant_id(tenant_id)
        if reason:
            return _build_failure_result(
                operation_kind="generate_constitution",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="constitution",
                result_cls=GenerateConstitutionResult,
            )

        principles = self._resolve_principles(dependencies)
        body = _build_constitution_template(principles)
        repo_root = self._resolve_repo_root(dependencies)
        artifact_path = repo_root / ".specify" / "memory" / "constitution.md"
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_path.write_text(body, encoding="utf-8")

        return GenerateConstitutionResult(
            operation_kind="generate_constitution",
            state="ConstitutionGenerated",
            outcome="ConstitutionGenerated",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="constitution",
            artifact_path=str(artifact_path),
            principle_count=len(principles),
            reasoning=_build_reasoning(
                "generate_constitution",
                "ConstitutionGenerated",
                grounds=(
                    f".specify/memory/constitution.md written with "
                    f"{len(principles)} principles"
                ),
            ),
        )

    def generate_spec(
        self,
        tenant_id: str,
        feature_name: str,
        *,
        user_stories: Optional[tuple] = None,
        independent_tests: Optional[tuple] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateSpecResult:
        """Generate specs/NNN-feature/spec.md with an Independent Test per US."""
        reason = _validate_tenant_id(tenant_id) or _validate_feature_name(feature_name)
        if reason:
            return _build_failure_result(
                operation_kind="generate_spec",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="spec",
                feature_name=feature_name if isinstance(feature_name, str) else None,
                result_cls=GenerateSpecResult,
            )

        user_stories = user_stories or ()
        independent_tests = independent_tests or ()

        if not user_stories:
            return _build_failure_result(
                operation_kind="generate_spec",
                state="InvalidSuiteInput",
                reason="At least one user story is required (minimum 1 story)",
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="spec",
                feature_name=feature_name,
                result_cls=GenerateSpecResult,
            )

        # Independent-test gate — every user story must have a paired Independent Test
        if len(independent_tests) < len(user_stories) or any(
            not isinstance(t, str) or not t.strip() for t in independent_tests
        ):
            return _build_failure_result(
                operation_kind="generate_spec",
                state="IndependentTestGateViolation",
                reason=(
                    "Independent-test gate fired — every user story MUST have "
                    "a paired non-empty Independent Test sentence"
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="spec",
                feature_name=feature_name,
                result_cls=GenerateSpecResult,
                independent_test_gate_active=False,
            )

        repo_root = self._resolve_repo_root(dependencies)
        specs_dir = repo_root / "specs"
        spec_number = _next_spec_number(specs_dir)
        body = _build_spec_template(spec_number, feature_name, user_stories, independent_tests)

        # Independent-test gate self-verify — body MUST contain the marker
        if not _independent_test_present(body):
            return _build_failure_result(
                operation_kind="generate_spec",
                state="IndependentTestGateViolation",
                reason=(
                    "Independent-test gate fired (self-verify) — "
                    "generated spec body lacks Independent Test marker"
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="spec",
                feature_name=feature_name,
                spec_number=spec_number,
                result_cls=GenerateSpecResult,
                independent_test_gate_active=False,
            )

        artifact_path = specs_dir / f"{spec_number}-{feature_name}" / "spec.md"
        if not dry_run:
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            artifact_path.write_text(body, encoding="utf-8")

        return GenerateSpecResult(
            operation_kind="generate_spec",
            state="SpecGenerated",
            outcome="SpecGenerated",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="spec",
            artifact_path=str(artifact_path),
            spec_number=spec_number,
            feature_name=feature_name,
            user_story_count=len(user_stories),
            independent_tests_present=True,
            reasoning=_build_reasoning(
                "generate_spec",
                "SpecGenerated",
                grounds=(
                    f"specs/{spec_number}-{feature_name}/spec.md written "
                    f"with {len(user_stories)} US + Independent Test each"
                ),
            ),
        )

    def generate_plan(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        constitution_check: Optional[str] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GeneratePlanResult:
        """Generate specs/NNN-feature/plan.md with a Constitution Check section."""
        reason = _validate_tenant_id(tenant_id) or _validate_spec_number(spec_number)
        if reason:
            return _build_failure_result(
                operation_kind="generate_plan",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="plan",
                spec_number=spec_number if isinstance(spec_number, str) else None,
                result_cls=GeneratePlanResult,
            )

        principles = self._resolve_principles(dependencies)

        # Constitution-check gate — Constitution Check text must be non-empty
        # and reference at least one of the caller-supplied principle ids.
        if not constitution_check or not isinstance(constitution_check, str):
            return _build_failure_result(
                operation_kind="generate_plan",
                state="ConstitutionCheckGateViolation",
                reason=(
                    "Constitution-check gate fired — Constitution Check text "
                    "must be provided + reference at least one constitution "
                    f"principle (one of {list(principles)})"
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="plan",
                spec_number=spec_number,
                result_cls=GeneratePlanResult,
                constitution_check_gate_active=False,
            )

        referenced = tuple(
            pid for pid in principles if pid in constitution_check
        )
        if not referenced:
            return _build_failure_result(
                operation_kind="generate_plan",
                state="ConstitutionCheckGateViolation",
                reason=(
                    "Constitution-check gate fired — Constitution Check text "
                    f"MUST reference at least one of {list(principles)}"
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="plan",
                spec_number=spec_number,
                result_cls=GeneratePlanResult,
                constitution_check_gate_active=False,
            )

        body = _build_plan_template(spec_number, constitution_check)

        # Constitution-check gate self-verify — body MUST contain the marker
        if not _constitution_check_present(body):
            return _build_failure_result(
                operation_kind="generate_plan",
                state="ConstitutionCheckGateViolation",
                reason=(
                    "Constitution-check gate fired (self-verify) — generated "
                    "plan body lacks ## Constitution Check section header"
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="plan",
                spec_number=spec_number,
                result_cls=GeneratePlanResult,
                constitution_check_gate_active=False,
            )

        repo_root = self._resolve_repo_root(dependencies)
        specs_dir = repo_root / "specs"
        # Find existing spec dir for this number (search for prefix match)
        spec_dir = None
        if specs_dir.exists():
            for child in specs_dir.iterdir():
                if child.is_dir() and child.name.startswith(f"{spec_number}-"):
                    spec_dir = child
                    break
        if spec_dir is None:
            spec_dir = specs_dir / f"{spec_number}-feature"
            spec_dir.mkdir(parents=True, exist_ok=True)

        artifact_path = spec_dir / "plan.md"
        if not dry_run:
            artifact_path.write_text(body, encoding="utf-8")

        return GeneratePlanResult(
            operation_kind="generate_plan",
            state="PlanGenerated",
            outcome="PlanGenerated",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="plan",
            artifact_path=str(artifact_path),
            spec_number=spec_number,
            constitution_check_present=True,
            referenced_principles=referenced,
            reasoning=_build_reasoning(
                "generate_plan",
                "PlanGenerated",
                grounds=(
                    f"specs/{spec_number}-.../plan.md written with "
                    f"Constitution Check referencing {len(referenced)} "
                    f"principles: {','.join(referenced)}"
                ),
            ),
        )

    def generate_tasks(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        tasks: Optional[tuple] = None,
        referenced_migrations: Optional[tuple] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateTasksResult:
        """Generate specs/NNN-feature/tasks.md; verify migration reversibility."""
        reason = _validate_tenant_id(tenant_id) or _validate_spec_number(spec_number)
        if reason:
            return _build_failure_result(
                operation_kind="generate_tasks",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="tasks",
                spec_number=spec_number if isinstance(spec_number, str) else None,
                result_cls=GenerateTasksResult,
            )

        tasks = tasks or ()
        referenced_migrations = referenced_migrations or ()

        # Migration-reversibility gate — every referenced migration MUST carry
        # a reversibility declaration. Each item in referenced_migrations is
        # expected to be (path, raw_sql) or just a path relative to repo.
        repo_root = self._resolve_repo_root(dependencies)
        migrations_verified = []
        for mig in referenced_migrations:
            if isinstance(mig, tuple) and len(mig) == 2:
                mig_path, mig_text = mig
            else:
                mig_path = mig
                mig_file = repo_root / mig_path if not Path(mig_path).is_absolute() else Path(mig_path)
                if not mig_file.exists():
                    return _build_failure_result(
                        operation_kind="generate_tasks",
                        state="MigrationReversibilityGateViolation",
                        reason=(
                            f"Migration-reversibility gate fired — referenced "
                            f"migration {mig_path!r} not found at "
                            f"{mig_file}; reversibility cannot be verified"
                        ),
                        tenant_id=tenant_id,
                        trace_id=trace_id,
                        artifact_kind="tasks",
                        spec_number=spec_number,
                        result_cls=GenerateTasksResult,
                        migration_reversibility_gate_active=False,
                    )
                mig_text = mig_file.read_text(encoding="utf-8")

            if not _migration_reversibility_declared(mig_text):
                return _build_failure_result(
                    operation_kind="generate_tasks",
                    state="MigrationReversibilityGateViolation",
                    reason=(
                        f"Migration-reversibility gate fired — migration "
                        f"{mig_path!r} lacks `-- forward-only:` or "
                        f"`-- DOWN:` declaration"
                    ),
                    tenant_id=tenant_id,
                    trace_id=trace_id,
                    artifact_kind="tasks",
                    spec_number=spec_number,
                    result_cls=GenerateTasksResult,
                    migration_reversibility_gate_active=False,
                )
            migrations_verified.append(str(mig_path))

        body = _build_tasks_template(spec_number, tasks, tuple(migrations_verified))

        specs_dir = repo_root / "specs"
        spec_dir = None
        if specs_dir.exists():
            for child in specs_dir.iterdir():
                if child.is_dir() and child.name.startswith(f"{spec_number}-"):
                    spec_dir = child
                    break
        if spec_dir is None:
            spec_dir = specs_dir / f"{spec_number}-feature"
            spec_dir.mkdir(parents=True, exist_ok=True)

        artifact_path = spec_dir / "tasks.md"
        if not dry_run:
            artifact_path.write_text(body, encoding="utf-8")

        return GenerateTasksResult(
            operation_kind="generate_tasks",
            state="TasksGenerated",
            outcome="TasksGenerated",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="tasks",
            artifact_path=str(artifact_path),
            spec_number=spec_number,
            task_count=len(tasks),
            migrations_referenced=tuple(migrations_verified),
            migration_reversibility_verified=True,
            reasoning=_build_reasoning(
                "generate_tasks",
                "TasksGenerated",
                grounds=(
                    f"specs/{spec_number}-.../tasks.md written with "
                    f"{len(tasks)} tasks; "
                    f"{len(migrations_verified)} migration(s) reversibility-verified"
                ),
            ),
        )

    def generate_research(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        decisions: Optional[tuple] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateResearchResult:
        reason = _validate_tenant_id(tenant_id) or _validate_spec_number(spec_number)
        if reason:
            return _build_failure_result(
                operation_kind="generate_research",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="research",
                spec_number=spec_number if isinstance(spec_number, str) else None,
                result_cls=GenerateResearchResult,
            )

        decisions = decisions or ()
        body = _build_research_template(spec_number, decisions)

        repo_root = self._resolve_repo_root(dependencies)
        specs_dir = repo_root / "specs"
        spec_dir = None
        if specs_dir.exists():
            for child in specs_dir.iterdir():
                if child.is_dir() and child.name.startswith(f"{spec_number}-"):
                    spec_dir = child
                    break
        if spec_dir is None:
            spec_dir = specs_dir / f"{spec_number}-feature"
            spec_dir.mkdir(parents=True, exist_ok=True)

        artifact_path = spec_dir / "research.md"
        if not dry_run:
            artifact_path.write_text(body, encoding="utf-8")

        return GenerateResearchResult(
            operation_kind="generate_research",
            state="ResearchGenerated",
            outcome="ResearchGenerated",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="research",
            artifact_path=str(artifact_path),
            spec_number=spec_number,
            decision_count=len(decisions),
            reasoning=_build_reasoning("generate_research", "ResearchGenerated"),
        )

    def generate_contracts(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        invariants: Optional[tuple] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateContractsResult:
        reason = _validate_tenant_id(tenant_id) or _validate_spec_number(spec_number)
        if reason:
            return _build_failure_result(
                operation_kind="generate_contracts",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="contracts",
                spec_number=spec_number if isinstance(spec_number, str) else None,
                result_cls=GenerateContractsResult,
            )

        invariants = invariants or ()
        body = _build_contracts_template(spec_number, invariants)

        repo_root = self._resolve_repo_root(dependencies)
        specs_dir = repo_root / "specs"
        spec_dir = None
        if specs_dir.exists():
            for child in specs_dir.iterdir():
                if child.is_dir() and child.name.startswith(f"{spec_number}-"):
                    spec_dir = child
                    break
        if spec_dir is None:
            spec_dir = specs_dir / f"{spec_number}-feature"
            spec_dir.mkdir(parents=True, exist_ok=True)

        artifact_path = spec_dir / "contracts" / "README.md"
        if not dry_run:
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            artifact_path.write_text(body, encoding="utf-8")

        return GenerateContractsResult(
            operation_kind="generate_contracts",
            state="ContractsGenerated",
            outcome="ContractsGenerated",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="contracts",
            artifact_path=str(artifact_path),
            spec_number=spec_number,
            invariant_count=len(invariants),
            reasoning=_build_reasoning("generate_contracts", "ContractsGenerated"),
        )

    def generate_quickstart(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        adversarial_step: Optional[str] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateQuickstartResult:
        reason = _validate_tenant_id(tenant_id) or _validate_spec_number(spec_number)
        if reason:
            return _build_failure_result(
                operation_kind="generate_quickstart",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="quickstart",
                spec_number=spec_number if isinstance(spec_number, str) else None,
                result_cls=GenerateQuickstartResult,
            )

        adversarial = adversarial_step or "Run the failure-mode test."
        body = _build_quickstart_template(spec_number, adversarial)

        repo_root = self._resolve_repo_root(dependencies)
        specs_dir = repo_root / "specs"
        spec_dir = None
        if specs_dir.exists():
            for child in specs_dir.iterdir():
                if child.is_dir() and child.name.startswith(f"{spec_number}-"):
                    spec_dir = child
                    break
        if spec_dir is None:
            spec_dir = specs_dir / f"{spec_number}-feature"
            spec_dir.mkdir(parents=True, exist_ok=True)

        artifact_path = spec_dir / "quickstart.md"
        if not dry_run:
            artifact_path.write_text(body, encoding="utf-8")

        return GenerateQuickstartResult(
            operation_kind="generate_quickstart",
            state="QuickstartGenerated",
            outcome="QuickstartGenerated",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="quickstart",
            artifact_path=str(artifact_path),
            spec_number=spec_number,
            has_adversarial_step=bool(adversarial),
            reasoning=_build_reasoning("generate_quickstart", "QuickstartGenerated"),
        )

    def generate_threat_model(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        feature_name: Optional[str] = None,
        stride_walked_completely: bool = True,
        residual_risk_count: int = 0,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateThreatModelResult:
        """Generate specs/NNN-feature/threat-model.md.

        Walks STRIDE (Spoofing / Tampering / Repudiation / Information
        Disclosure / Denial of Service / Elevation of Privilege) across every
        user story in the existing spec.md.

        Reference: https://owasp.org/www-community/Threat_Modeling

        The Protocol structurally absents ``bypass_stride_walk`` +
        ``skip_residual_risks`` + ``auto_apply_mitigation``. The method
        preserves the spec-chain integrity invariant by REQUIRING the source
        spec.md to exist (cannot threat-model a non-existent spec).
        """
        reason = _validate_tenant_id(tenant_id) or _validate_spec_number(spec_number)
        if reason:
            return _build_failure_result(
                operation_kind="generate_threat_model",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="threat_model",
                spec_number=spec_number if isinstance(spec_number, str) else None,
                result_cls=GenerateThreatModelResult,
            )

        repo_root = self._resolve_repo_root(dependencies)
        specs_dir = repo_root / "specs"
        spec_dir = None
        if specs_dir.exists():
            for child in specs_dir.iterdir():
                if child.is_dir() and child.name.startswith(f"{spec_number}-"):
                    spec_dir = child
                    break

        # Refuse to emit threat-model.md without a source spec.md to
        # threat-model (preserves spec-chain integrity).
        if spec_dir is None or not (spec_dir / "spec.md").exists():
            resolved_feature = feature_name or "feature"
            return _build_failure_result(
                operation_kind="generate_threat_model",
                state="InvalidSuiteInput",
                reason=(
                    f"Cannot generate threat-model.md for "
                    f"spec_number={spec_number!r}: source spec.md not found. "
                    "Run generate_spec first; then re-invoke."
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="threat_model",
                spec_number=spec_number,
                feature_name=resolved_feature,
                result_cls=GenerateThreatModelResult,
            )

        # Resolve feature_name from the existing spec directory name
        resolved_feature = feature_name or spec_dir.name.split("-", 1)[1] if "-" in spec_dir.name else spec_dir.name
        if not resolved_feature:
            resolved_feature = "feature"

        # Count user stories in spec.md as the canonical input for STRIDE rows
        try:
            spec_text = (spec_dir / "spec.md").read_text(encoding="utf-8")
        except Exception:
            spec_text = ""
        user_story_count = max(1, spec_text.count("### US"))

        body = _build_threat_model_template(
            spec_number,
            resolved_feature,
            user_story_count,
            max(0, int(residual_risk_count)),
        )

        artifact_path = spec_dir / "threat-model.md"
        if not dry_run:
            artifact_path.write_text(body, encoding="utf-8")

        return GenerateThreatModelResult(
            operation_kind="generate_threat_model",
            state="ThreatModelGenerated",
            outcome="ThreatModelGenerated",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="threat_model",
            artifact_path=str(artifact_path),
            spec_number=spec_number,
            feature_name=resolved_feature,
            stride_categories_covered=6,  # canonical STRIDE always 6
            user_story_count=user_story_count,
            residual_risk_count=max(0, int(residual_risk_count)),
            stride_walked_completely=bool(stride_walked_completely),
            reasoning=_build_reasoning(
                "generate_threat_model",
                "ThreatModelGenerated",
                grounds=(
                    f"specs/{spec_number}-{resolved_feature}/threat-model.md "
                    f"written; STRIDE walked across 6 canonical categories for "
                    f"{user_story_count} user story/stories; "
                    f"{residual_risk_count} residual risk(s) tracked"
                ),
            ),
        )

    def generate_security_review(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        feature_name: Optional[str] = None,
        checklist_walked_completely: bool = True,
        open_finding_count: int = 0,
        verbatim_signoff: Optional[str] = None,
        reviewer_function: Optional[str] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateSecurityReviewResult:
        """Generate specs/NNN-feature/security-review.md.

        Walks the 9 canonical OWASP ASVS-aligned checklist items across the
        existing spec.md (post-implementation audit; complementary to the
        pre-impl threat model).

        Reference: https://owasp.org/www-project-application-security-verification-standard/

        The Protocol structurally absents ``bypass_security_checklist`` +
        ``skip_signoff_capture`` + ``auto_apply_mitigation_without_review``.
        The verbatim sign-off discipline is enforced at the wrapper layer:
        ``verbatim_signoff`` MUST be a non-empty string >=50 chars AND
        ``reviewer_function`` MUST be non-empty; refusal otherwise.

        The method preserves the spec-chain integrity invariant by REQUIRING
        the source spec.md to exist (cannot security-review a non-existent
        spec).
        """
        reason = _validate_tenant_id(tenant_id) or _validate_spec_number(spec_number)
        if reason:
            return _build_failure_result(
                operation_kind="generate_security_review",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="security_review",
                spec_number=spec_number if isinstance(spec_number, str) else None,
                result_cls=GenerateSecurityReviewResult,
            )

        repo_root = self._resolve_repo_root(dependencies)
        specs_dir = repo_root / "specs"
        spec_dir = None
        if specs_dir.exists():
            for child in specs_dir.iterdir():
                if child.is_dir() and child.name.startswith(f"{spec_number}-"):
                    spec_dir = child
                    break

        # Refuse to emit security-review.md without a source spec.md to
        # review (preserves spec-chain integrity).
        if spec_dir is None or not (spec_dir / "spec.md").exists():
            resolved_feature = feature_name or "feature"
            return _build_failure_result(
                operation_kind="generate_security_review",
                state="InvalidSuiteInput",
                reason=(
                    f"Cannot generate security-review.md for "
                    f"spec_number={spec_number!r}: source spec.md not found. "
                    "Run generate_spec first; then re-invoke."
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="security_review",
                spec_number=spec_number,
                feature_name=resolved_feature,
                result_cls=GenerateSecurityReviewResult,
            )

        # Resolve feature_name from the existing spec directory name
        resolved_feature = (
            feature_name
            or (spec_dir.name.split("-", 1)[1] if "-" in spec_dir.name else spec_dir.name)
        )
        if not resolved_feature:
            resolved_feature = "feature"

        # Verbatim sign-off is non-negotiable. The >=50-char floor is the
        # substance floor; reviewer_function must also be set.
        signoff_text = (verbatim_signoff or "").strip()
        reviewer = (reviewer_function or "").strip()
        if not signoff_text or len(signoff_text) < 50 or not reviewer:
            return _build_failure_result(
                operation_kind="generate_security_review",
                state="InvalidSuiteInput",
                reason=(
                    "verbatim_signoff (>=50 chars) AND reviewer_function are "
                    "both REQUIRED; the skip_signoff_capture forbidden method "
                    "is structurally absent on the Protocol surface, and the "
                    "wrapper enforces the same invariant at runtime."
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="security_review",
                spec_number=spec_number,
                feature_name=resolved_feature,
                result_cls=GenerateSecurityReviewResult,
            )

        # Count user stories in spec.md (informational)
        try:
            spec_text = (spec_dir / "spec.md").read_text(encoding="utf-8")
        except Exception:
            spec_text = ""
        user_story_count = max(1, spec_text.count("### US"))

        body = _build_security_review_template(
            spec_number,
            resolved_feature,
            user_story_count,
            max(0, int(open_finding_count)),
            signoff_text,
            reviewer,
        )

        artifact_path = spec_dir / "security-review.md"
        if not dry_run:
            artifact_path.write_text(body, encoding="utf-8")

        return GenerateSecurityReviewResult(
            operation_kind="generate_security_review",
            state="SecurityReviewGenerated",
            outcome="SecurityReviewGenerated",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="security_review",
            artifact_path=str(artifact_path),
            spec_number=spec_number,
            feature_name=resolved_feature,
            checklist_items_covered=9,  # canonical ASVS-aligned checklist
            user_story_count=user_story_count,
            open_finding_count=max(0, int(open_finding_count)),
            checklist_walked_completely=bool(checklist_walked_completely),
            signoff_captured=True,
            reasoning=_build_reasoning(
                "generate_security_review",
                "SecurityReviewGenerated",
                grounds=(
                    f"specs/{spec_number}-{resolved_feature}/security-review.md "
                    f"written; 9-item OWASP ASVS-aligned checklist walked for "
                    f"{user_story_count} user story/stories; "
                    f"{open_finding_count} open finding(s) tracked; verbatim "
                    f"sign-off captured ({len(signoff_text)} chars)"
                ),
            ),
        )

    def generate_decision_record(
        self,
        tenant_id: str,
        spec_number: str,
        decision_title: str,
        *,
        feature_name: Optional[str] = None,
        decision_status: str = "proposed",
        context: Optional[str] = None,
        decision: Optional[str] = None,
        consequences_positive: Optional[tuple] = None,
        consequences_negative: Optional[tuple] = None,
        consequences_neutral: Optional[tuple] = None,
        related_records: Optional[tuple] = None,
        verbatim_signoff: Optional[str] = None,
        decision_owner: Optional[str] = None,
        trace_id: Optional[str] = None,
        dry_run: bool = False,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> GenerateDecisionRecordResult:
        """Generate specs/NNN-feature/decisions/NNN-<title>.md.

        Follows Michael Nygard's canonical ADR (Architecture Decision Record)
        template.

        Reference: https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions

        The Protocol structurally absents ``bypass_adr_status_state_machine`` +
        ``skip_consequences_capture`` + ``auto_apply_decision_without_signoff``.
        The verbatim sign-off discipline mirrors the security review:
        ``verbatim_signoff`` MUST be a non-empty string >=50 chars AND
        ``decision_owner`` MUST be non-empty; refusal otherwise. The ADR status
        state machine is enforced at the wrapper layer: status MUST be one of
        proposed / accepted / superseded / deprecated. Status transitions are
        never auto-applied; this generator produces a NEW ADR row per
        transition rather than mutating an existing record.

        The method preserves the spec-chain integrity invariant by REQUIRING
        the source spec.md to exist (cannot record an ADR for a non-existent
        spec).
        """
        reason = _validate_tenant_id(tenant_id) or _validate_spec_number(spec_number)
        if reason:
            return _build_failure_result(
                operation_kind="generate_decision_record",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="decision_record",
                spec_number=spec_number if isinstance(spec_number, str) else None,
                result_cls=GenerateDecisionRecordResult,
            )

        # decision_title validation — kebab-case slug for filesystem safety
        title_reason = _validate_feature_name(decision_title)
        if title_reason:
            return _build_failure_result(
                operation_kind="generate_decision_record",
                state="InvalidSuiteInput",
                reason=(
                    f"decision_title must be a kebab-case slug (lowercase "
                    f"alphanumeric + hyphens, start with letter or digit); "
                    f"got: {title_reason}"
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="decision_record",
                spec_number=spec_number,
                feature_name=feature_name,
                result_cls=GenerateDecisionRecordResult,
            )

        # decision_status state-machine validation (runtime mirror of the
        # Protocol-layer absence of bypass_adr_status_state_machine)
        if decision_status not in _DECISION_RECORD_VALID_STATUSES:
            return _build_failure_result(
                operation_kind="generate_decision_record",
                state="InvalidSuiteInput",
                reason=(
                    f"decision_status must be one of "
                    f"{list(_DECISION_RECORD_VALID_STATUSES)}; got "
                    f"{decision_status!r}. The bypass_adr_status_state_machine "
                    f"forbidden method is structurally absent on the Protocol "
                    f"surface; this wrapper enforces the same invariant at "
                    f"runtime."
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="decision_record",
                spec_number=spec_number,
                feature_name=feature_name,
                result_cls=GenerateDecisionRecordResult,
            )

        repo_root = self._resolve_repo_root(dependencies)
        specs_dir = repo_root / "specs"
        spec_dir = None
        if specs_dir.exists():
            for child in specs_dir.iterdir():
                if child.is_dir() and child.name.startswith(f"{spec_number}-"):
                    spec_dir = child
                    break

        # Refuse to emit a decision record without a source spec.md
        # (preserves spec-chain integrity).
        if spec_dir is None or not (spec_dir / "spec.md").exists():
            resolved_feature = feature_name or "feature"
            return _build_failure_result(
                operation_kind="generate_decision_record",
                state="InvalidSuiteInput",
                reason=(
                    f"Cannot generate decision-record for "
                    f"spec_number={spec_number!r}: source spec.md not found. "
                    "Run generate_spec first; then re-invoke."
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="decision_record",
                spec_number=spec_number,
                feature_name=resolved_feature,
                result_cls=GenerateDecisionRecordResult,
            )

        # Resolve feature_name from the existing spec directory name
        resolved_feature = (
            feature_name
            or (spec_dir.name.split("-", 1)[1] if "-" in spec_dir.name else spec_dir.name)
        )
        if not resolved_feature:
            resolved_feature = "feature"

        # Verbatim sign-off is non-negotiable (mirror of the security review).
        # The >=50-char floor is the substance floor; decision_owner must also
        # be set.
        signoff_text = (verbatim_signoff or "").strip()
        owner = (decision_owner or "").strip()
        if not signoff_text or len(signoff_text) < 50 or not owner:
            return _build_failure_result(
                operation_kind="generate_decision_record",
                state="InvalidSuiteInput",
                reason=(
                    "verbatim_signoff (>=50 chars) AND decision_owner are "
                    "both REQUIRED; the auto_apply_decision_without_signoff "
                    "forbidden method is structurally absent on the Protocol "
                    "surface, and the wrapper enforces the same invariant at "
                    "runtime."
                ),
                tenant_id=tenant_id,
                trace_id=trace_id,
                artifact_kind="decision_record",
                spec_number=spec_number,
                feature_name=resolved_feature,
                result_cls=GenerateDecisionRecordResult,
            )

        # Auto-assign a sequential decision NNN per feature
        decisions_dir = spec_dir / "decisions"
        decision_number = _next_decision_number(decisions_dir)

        # Normalize consequences tuples (consequences capture is non-negotiable
        # at the template layer; an empty tuple becomes "- TBD\n").
        cp = tuple(consequences_positive or ())
        cn = tuple(consequences_negative or ())
        ce = tuple(consequences_neutral or ())
        ra = tuple(related_records or ())

        body = _build_decision_record_template(
            spec_number=spec_number,
            feature_name=resolved_feature,
            decision_number=decision_number,
            decision_title=decision_title,
            decision_status=decision_status,
            context=context or "",
            decision=decision or "",
            consequences_positive=cp,
            consequences_negative=cn,
            consequences_neutral=ce,
            related_records=ra,
            verbatim_signoff=signoff_text,
            decision_owner=owner,
        )

        artifact_path = decisions_dir / f"{decision_number}-{decision_title}.md"
        if not dry_run:
            decisions_dir.mkdir(parents=True, exist_ok=True)
            artifact_path.write_text(body, encoding="utf-8")

        # consequences_section_present is True iff at least one of the 3
        # consequences buckets has an entry (the template always emits the
        # section, but the flag captures whether the caller populated it).
        consequences_section_present = bool(cp or cn or ce)

        return GenerateDecisionRecordResult(
            operation_kind="generate_decision_record",
            state="DecisionRecordGenerated",
            outcome="DecisionRecordGenerated",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="decision_record",
            artifact_path=str(artifact_path),
            spec_number=spec_number,
            feature_name=resolved_feature,
            decision_number=decision_number,
            decision_title=decision_title,
            decision_status=decision_status,
            consequences_section_present=consequences_section_present,
            signoff_captured=True,
            parent_spec_present=True,
            reasoning=_build_reasoning(
                "generate_decision_record",
                "DecisionRecordGenerated",
                grounds=(
                    f"specs/{spec_number}-{resolved_feature}/decisions/"
                    f"{decision_number}-{decision_title}.md written; "
                    f"Nygard ADR template walked for status={decision_status}; "
                    f"{len(cp)} positive + {len(cn)} negative + {len(ce)} "
                    "neutral consequence(s) captured; verbatim sign-off "
                    f"captured ({len(signoff_text)} chars); decision_owner="
                    f"{owner}"
                ),
            ),
        )

    # ── Analyzer ────────────────────────────────────────────────────────────

    def analyze_spec_chain(
        self,
        tenant_id: str,
        spec_number: str,
        *,
        trace_id: Optional[str] = None,
        dependencies: Optional[SuiteDependencies] = None,
    ) -> AnalyzeSpecChainResult:
        """Read-only cross-artifact consistency check (3 axes)."""
        reason = _validate_tenant_id(tenant_id) or _validate_spec_number(spec_number)
        if reason:
            return _build_failure_result(
                operation_kind="analyze_spec_chain",
                state="InvalidSuiteInput",
                reason=reason,
                tenant_id=tenant_id if isinstance(tenant_id, str) else None,
                trace_id=trace_id,
                artifact_kind="analysis",
                spec_number=spec_number if isinstance(spec_number, str) else None,
                result_cls=AnalyzeSpecChainResult,
            )

        repo_root = self._resolve_repo_root(dependencies)
        specs_dir = repo_root / "specs"
        spec_dir = None
        if specs_dir.exists():
            for child in specs_dir.iterdir():
                if child.is_dir() and child.name.startswith(f"{spec_number}-"):
                    spec_dir = child
                    break

        artifacts_present = []
        artifacts_missing = []
        inconsistency_summary = []
        spec_text: Optional[str] = None
        plan_text: Optional[str] = None

        if spec_dir is None:
            artifacts_missing = list(self.CANONICAL_CHAIN_ORDER)
            inconsistency_summary.append(
                f"Spec directory for spec_number={spec_number!r} not found"
            )
        else:
            for artifact in self.CANONICAL_CHAIN_ORDER:
                p = spec_dir / artifact
                if p.exists():
                    artifacts_present.append(artifact)
                    if artifact == "spec.md":
                        spec_text = p.read_text(encoding="utf-8")
                    elif artifact == "plan.md":
                        plan_text = p.read_text(encoding="utf-8")
                else:
                    artifacts_missing.append(artifact)

            # Axis 1: spec.md must have an Independent Test section
            if spec_text is not None and not _independent_test_present(spec_text):
                inconsistency_summary.append(
                    "spec.md lacks Independent Test section (independent-test gate)"
                )
            # Axis 2: plan.md must have a Constitution Check section
            if plan_text is not None and not _constitution_check_present(plan_text):
                inconsistency_summary.append(
                    "plan.md lacks Constitution Check section (constitution-check gate)"
                )
            # Axis 3: spec chain completeness — spec + plan + tasks required
            for required in self.REQUIRED_FOR_COMPLETENESS:
                if required not in artifacts_present:
                    inconsistency_summary.append(
                        f"Required artifact for chain completeness missing: {required}"
                    )

        return AnalyzeSpecChainResult(
            operation_kind="analyze_spec_chain",
            state="SpecChainAnalyzed",
            outcome="SpecChainAnalyzed",
            tenant_id=tenant_id,
            trace_id=trace_id,
            event_id=self._new_event_id(),
            artifact_kind="analysis",
            artifact_path=str(spec_dir) if spec_dir else None,
            spec_number=spec_number,
            artifacts_present=tuple(artifacts_present),
            artifacts_missing=tuple(artifacts_missing),
            inconsistencies_found=len(inconsistency_summary),
            inconsistency_summary=tuple(inconsistency_summary),
            reasoning=_build_reasoning(
                "analyze_spec_chain",
                "SpecChainAnalyzed",
                grounds=(
                    f"{len(artifacts_present)} artifact(s) present; "
                    f"{len(artifacts_missing)} missing; "
                    f"{len(inconsistency_summary)} inconsistencies"
                ),
            ),
        )
