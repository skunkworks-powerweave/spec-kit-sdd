"""spec-kit-sdd — a gate-enforced spec-driven-development artifact suite.

Generate a feature's spec-kit chain (constitution, spec, plan, tasks,
research, contracts, quickstart, threat model, security review, decision
record) and run a read-only cross-artifact consistency analysis. The
generators enforce three structural gates: a spec.md must carry an Independent
Test section per user story, a plan.md must carry a Constitution Check
referencing at least one caller-supplied constitution principle, and a
tasks.md that references a migration must verify that migration declares a
reversibility marker. Every generator self-verifies its rendered output before
writing.

Public API:

    from spec_kit_sdd import (
        SpecKitSuite, SpecKitSuiteService, SuiteDependencies,
        DEFAULT_CONSTITUTION_PRINCIPLES,
        VALID_OPERATIONS, VALID_ARTIFACT_KINDS, FORBIDDEN_OUTPUT_KINDS,
        SpecKitInvocationsPersistence,
        ConstitutionCheckGateViolation, IndependentTestGateViolation,
        MigrationReversibilityGateViolation, InvalidSuiteInput,
    )

Domain-neutral: the constitution's principle ids are caller-supplied (default
to a small neutral example set), and the persistence table / ledger paths are
caller-configurable. Stdlib only. See ``docs/API.md`` and ``examples/minimal``.
"""
from __future__ import annotations

from .persistence import SpecKitInvocationsPersistence
from .suite_service import (
    DEFAULT_CONSTITUTION_PRINCIPLES,
    FORBIDDEN_OUTPUT_KINDS,
    SUITE_RESULT_STATES,
    SUITE_VALID_OUTCOMES,
    VALID_ARTIFACT_KINDS,
    VALID_OPERATIONS,
    AnalyzeSpecChainResult,
    ConstitutionCheckGateViolation,
    GenerateConstitutionResult,
    GenerateContractsResult,
    GenerateDecisionRecordResult,
    GeneratePlanResult,
    GenerateQuickstartResult,
    GenerateResearchResult,
    GenerateSecurityReviewResult,
    GenerateSpecResult,
    GenerateTasksResult,
    GenerateThreatModelResult,
    IndependentTestGateViolation,
    InvalidSuiteInput,
    MigrationReversibilityGateViolation,
    SpecKitSuite,
    SpecKitSuiteService,
    SuiteDependencies,
)

__all__ = [
    # Suite
    "SpecKitSuite",
    "SpecKitSuiteService",
    "SuiteDependencies",
    "DEFAULT_CONSTITUTION_PRINCIPLES",
    # Vocabularies
    "VALID_OPERATIONS",
    "VALID_ARTIFACT_KINDS",
    "FORBIDDEN_OUTPUT_KINDS",
    "SUITE_RESULT_STATES",
    "SUITE_VALID_OUTCOMES",
    # Results
    "GenerateConstitutionResult",
    "GenerateSpecResult",
    "GeneratePlanResult",
    "GenerateTasksResult",
    "GenerateResearchResult",
    "GenerateContractsResult",
    "GenerateQuickstartResult",
    "GenerateThreatModelResult",
    "GenerateSecurityReviewResult",
    "GenerateDecisionRecordResult",
    "AnalyzeSpecChainResult",
    # Exceptions
    "ConstitutionCheckGateViolation",
    "IndependentTestGateViolation",
    "MigrationReversibilityGateViolation",
    "InvalidSuiteInput",
    # Persistence
    "SpecKitInvocationsPersistence",
]

__version__ = "1.0.0"
