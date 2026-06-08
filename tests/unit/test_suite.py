"""Unit tests for the spec-driven-development suite generators + analyzer.

Covers the three structural gates (Independent Test, Constitution Check,
migration reversibility), output self-verification, and the read-only chain
analyzer. Stdlib only — runs on 3.9.
"""

from pathlib import Path

import pytest

from spec_kit_sdd import (
    SpecKitSuite,
    SuiteDependencies,
    VALID_ARTIFACT_KINDS,
    VALID_OPERATIONS,
)


@pytest.fixture()
def suite():
    return SpecKitSuite(constitution_principles=("P-1", "P-2", "P-3"))


@pytest.fixture()
def deps(tmp_path):
    return SuiteDependencies(repo_root=tmp_path)


def _make_spec(suite, deps, feature="user-export"):
    return suite.generate_spec(
        "tenant-A",
        feature,
        user_stories=("As a user I can export my data.",),
        independent_tests=("Call export and verify an archive is returned.",),
        dependencies=deps,
    )


# ── generate_spec: Independent Test gate ─────────────────────────────────────


def test_generate_spec_writes_artifact_with_required_header(suite, deps):
    r = _make_spec(suite, deps)
    assert r.outcome == "SpecGenerated"
    assert r.spec_number == "001"
    assert r.independent_tests_present is True
    text = Path(r.artifact_path).read_text(encoding="utf-8")
    # The generated artifact contains its required section header.
    assert "**Independent Test**" in text
    assert "## User Stories" in text


def test_generate_spec_requires_independent_test_section(suite, deps):
    # A user story with NO paired Independent Test must be refused by the gate.
    r = suite.generate_spec(
        "tenant-A",
        "no-test",
        user_stories=("As a user I can do a thing.",),
        independent_tests=(),
        dependencies=deps,
    )
    assert r.state == "IndependentTestGateViolation"
    assert r.independent_test_gate_active is False
    assert r.independent_tests_present is False


def test_generate_spec_rejects_blank_independent_test(suite, deps):
    r = suite.generate_spec(
        "tenant-A",
        "blank-test",
        user_stories=("story",),
        independent_tests=("   ",),
        dependencies=deps,
    )
    assert r.state == "IndependentTestGateViolation"


def test_generate_spec_requires_at_least_one_story(suite, deps):
    r = suite.generate_spec("tenant-A", "empty", user_stories=(), dependencies=deps)
    assert r.state == "InvalidSuiteInput"


def test_generate_spec_validates_feature_kebab_case(suite, deps):
    r = suite.generate_spec(
        "tenant-A", "Not Kebab", user_stories=("s",), independent_tests=("t",), dependencies=deps
    )
    assert r.state == "InvalidSuiteInput"


def test_generate_spec_dry_run_does_not_write(suite, deps, tmp_path):
    r = suite.generate_spec(
        "tenant-A",
        "dry",
        user_stories=("s",),
        independent_tests=("t",),
        dry_run=True,
        dependencies=deps,
    )
    assert r.outcome == "SpecGenerated"
    assert not Path(r.artifact_path).exists()


# ── generate_plan: Constitution Check gate ───────────────────────────────────


def test_generate_plan_refuses_without_constitution_check(suite, deps):
    _make_spec(suite, deps)
    # No constitution_check text at all -> gate violation (REFUSES).
    r = suite.generate_plan("tenant-A", "001", dependencies=deps)
    assert r.state == "ConstitutionCheckGateViolation"
    assert r.constitution_check_gate_active is False
    assert r.constitution_check_present is False


def test_generate_plan_refuses_constitution_check_without_principle(suite, deps):
    _make_spec(suite, deps)
    # Text supplied, but it references no known principle -> still refused.
    r = suite.generate_plan(
        "tenant-A", "001", constitution_check="Some prose with no principle id.", dependencies=deps
    )
    assert r.state == "ConstitutionCheckGateViolation"
    assert r.referenced_principles == ()


def test_generate_plan_passes_with_referenced_principle(suite, deps):
    _make_spec(suite, deps)
    r = suite.generate_plan(
        "tenant-A",
        "001",
        constitution_check="Honors P-2: input validated at every boundary.",
        dependencies=deps,
    )
    assert r.outcome == "PlanGenerated"
    assert r.constitution_check_present is True
    assert "P-2" in r.referenced_principles
    text = Path(r.artifact_path).read_text(encoding="utf-8")
    assert "## Constitution Check" in text


def test_generate_plan_honors_per_call_principles(deps):
    # A caller can override the constitution principles per dependencies.
    suite = SpecKitSuite(constitution_principles=("P-1",))
    suite.generate_spec(
        "t", "feat", user_stories=("s",), independent_tests=("x",), dependencies=deps
    )
    custom = SuiteDependencies(
        repo_root=deps.repo_root, constitution_principles=("ARCH-7",)
    )
    r = suite.generate_plan(
        "t", "001", constitution_check="Per ARCH-7, we shard by tenant.", dependencies=custom
    )
    assert r.outcome == "PlanGenerated"
    assert "ARCH-7" in r.referenced_principles


def test_generate_plan_validates_spec_number(suite, deps):
    r = suite.generate_plan("tenant-A", "1", constitution_check="P-1", dependencies=deps)
    assert r.state == "InvalidSuiteInput"


# ── generate_tasks: migration reversibility gate ─────────────────────────────


def test_generate_tasks_refuses_migration_without_reversibility(suite, deps):
    _make_spec(suite, deps)
    r = suite.generate_tasks(
        "tenant-A",
        "001",
        tasks=("Add a table",),
        referenced_migrations=(("001_x.sql", "CREATE TABLE x (id int);"),),
        dependencies=deps,
    )
    assert r.state == "MigrationReversibilityGateViolation"
    assert r.migration_reversibility_gate_active is False


@pytest.mark.parametrize("marker", ["-- forward-only:", "-- DOWN:", "-- forward-only"])
def test_generate_tasks_accepts_reversibility_markers(suite, deps, marker):
    _make_spec(suite, deps)
    r = suite.generate_tasks(
        "tenant-A",
        "001",
        tasks=("Add a table",),
        referenced_migrations=((f"001_x.sql", f"{marker} note\nCREATE TABLE x (id int);"),),
        dependencies=deps,
    )
    assert r.outcome == "TasksGenerated"
    assert r.migration_reversibility_verified is True
    assert "001_x.sql" in r.migrations_referenced


def test_generate_tasks_reads_migration_file_from_disk(suite, deps, tmp_path):
    _make_spec(suite, deps)
    mig = tmp_path / "db" / "002_y.sql"
    mig.parent.mkdir(parents=True, exist_ok=True)
    mig.write_text("-- DOWN: DROP TABLE y;\nCREATE TABLE y (id int);", encoding="utf-8")
    r = suite.generate_tasks(
        "tenant-A",
        "001",
        tasks=("y",),
        referenced_migrations=("db/002_y.sql",),
        dependencies=deps,
    )
    assert r.outcome == "TasksGenerated"


def test_generate_tasks_refuses_missing_migration_file(suite, deps):
    _make_spec(suite, deps)
    r = suite.generate_tasks(
        "tenant-A",
        "001",
        tasks=("z",),
        referenced_migrations=("db/nope.sql",),
        dependencies=deps,
    )
    assert r.state == "MigrationReversibilityGateViolation"


def test_generate_tasks_with_no_migrations_passes(suite, deps):
    _make_spec(suite, deps)
    r = suite.generate_tasks("tenant-A", "001", tasks=("a", "b"), dependencies=deps)
    assert r.outcome == "TasksGenerated"
    assert r.task_count == 2


# ── analyzer ─────────────────────────────────────────────────────────────────


def test_analyze_flags_chain_missing_independent_test(suite, deps):
    # Hand-write a spec.md WITHOUT an Independent Test section so the analyzer
    # surfaces the drift (the generator would never produce this).
    spec_dir = Path(deps.repo_root) / "specs" / "005-broken"
    spec_dir.mkdir(parents=True, exist_ok=True)
    (spec_dir / "spec.md").write_text(
        "# Feature Spec — broken\n\n## User Stories\n\n### US1: a story\n", encoding="utf-8"
    )
    r = suite.analyze_spec_chain("tenant-A", "005", dependencies=deps)
    assert r.outcome == "SpecChainAnalyzed"
    assert any("Independent Test" in s for s in r.inconsistency_summary)


def test_analyze_flags_missing_required_artifacts(suite, deps):
    # Only spec.md present -> plan.md + tasks.md missing for completeness.
    _make_spec(suite, deps)
    r = suite.analyze_spec_chain("tenant-A", "001", dependencies=deps)
    assert "plan.md" in r.artifacts_missing
    assert "tasks.md" in r.artifacts_missing
    assert any("chain completeness" in s for s in r.inconsistency_summary)


def test_analyze_clean_chain_has_no_gate_inconsistencies(suite, deps):
    _make_spec(suite, deps)
    suite.generate_plan(
        "tenant-A", "001", constitution_check="Honors P-1 isolation.", dependencies=deps
    )
    suite.generate_tasks("tenant-A", "001", tasks=("a",), dependencies=deps)
    r = suite.analyze_spec_chain("tenant-A", "001", dependencies=deps)
    # All 3 required artifacts present; no gate-header inconsistencies.
    for required in ("spec.md", "plan.md", "tasks.md"):
        assert required in r.artifacts_present
    assert not any("Independent Test" in s for s in r.inconsistency_summary)
    assert not any("Constitution Check" in s for s in r.inconsistency_summary)


def test_analyze_missing_spec_dir(suite, deps):
    r = suite.analyze_spec_chain("tenant-A", "099", dependencies=deps)
    assert r.outcome == "SpecChainAnalyzed"
    assert "spec.md" in r.artifacts_missing
    assert r.inconsistencies_found >= 1


# ── threat model / security review / decision record require a source spec ───


def test_threat_model_requires_source_spec(suite, deps):
    r = suite.generate_threat_model("tenant-A", "001", dependencies=deps)
    assert r.state == "InvalidSuiteInput"  # no spec.md yet


def test_threat_model_generates_after_spec(suite, deps):
    _make_spec(suite, deps)
    r = suite.generate_threat_model("tenant-A", "001", residual_risk_count=2, dependencies=deps)
    assert r.outcome == "ThreatModelGenerated"
    assert r.stride_categories_covered == 6
    text = Path(r.artifact_path).read_text(encoding="utf-8")
    assert "STRIDE Matrix" in text


def test_security_review_requires_verbatim_signoff(suite, deps):
    _make_spec(suite, deps)
    # Short verbatim is refused.
    r = suite.generate_security_review(
        "tenant-A", "001", verbatim_signoff="ok", reviewer_function="eng", dependencies=deps
    )
    assert r.state == "InvalidSuiteInput"


def test_security_review_generates_with_substantive_signoff(suite, deps):
    _make_spec(suite, deps)
    r = suite.generate_security_review(
        "tenant-A",
        "001",
        verbatim_signoff="Reviewed all 9 checklist items; tenant isolation confirmed via tests.",
        reviewer_function="security_engineering",
        open_finding_count=1,
        dependencies=deps,
    )
    assert r.outcome == "SecurityReviewGenerated"
    assert r.checklist_items_covered == 9
    assert r.signoff_captured is True


def test_decision_record_rejects_invalid_status(suite, deps):
    _make_spec(suite, deps)
    r = suite.generate_decision_record(
        "tenant-A",
        "001",
        "use-postgres",
        decision_status="maybe",
        verbatim_signoff="We adopt Postgres 15 after weighing operational cost and team skill.",
        decision_owner="eng",
        dependencies=deps,
    )
    assert r.state == "InvalidSuiteInput"


def test_decision_record_generates_and_auto_numbers(suite, deps):
    _make_spec(suite, deps)
    common = dict(
        verbatim_signoff="We adopt Postgres 15 after weighing operational cost and team skill.",
        decision_owner="platform_engineering",
        decision_status="accepted",
        consequences_positive=("Mature tooling",),
        dependencies=deps,
    )
    r1 = suite.generate_decision_record("tenant-A", "001", "use-postgres", **common)
    r2 = suite.generate_decision_record("tenant-A", "001", "shard-by-tenant", **common)
    assert r1.outcome == "DecisionRecordGenerated"
    assert r1.decision_number == "001"
    assert r2.decision_number == "002"  # auto-incremented within the feature
    assert r1.consequences_section_present is True
    text = Path(r1.artifact_path).read_text(encoding="utf-8")
    assert "## Consequences" in text and "Michael Nygard" in text


# ── vocabularies ─────────────────────────────────────────────────────────────


def test_vocabularies_are_frozensets_with_expected_members():
    assert "generate_plan" in VALID_OPERATIONS
    assert "analyze_spec_chain" in VALID_OPERATIONS
    assert "decision_record" in VALID_ARTIFACT_KINDS
    assert isinstance(VALID_OPERATIONS, frozenset)


def test_default_constitution_principles_exist():
    from spec_kit_sdd import DEFAULT_CONSTITUTION_PRINCIPLES

    assert DEFAULT_CONSTITUTION_PRINCIPLES == ("P-1", "P-2", "P-3")
