"""Minimal, runnable example — no domain dependencies, stdlib only.

    python examples/minimal/quickstart.py

Walks a feature's spec-kit chain end-to-end against a temp repo:
  - a spec.md is generated WITH an Independent Test per user story;
  - a plan.md REFUSES without a Constitution Check referencing a principle,
    then succeeds once one is supplied;
  - a tasks.md REFUSES a migration that lacks a reversibility marker, then
    succeeds once the marker is present;
  - the chain is analyzed for completeness + consistency.
"""
import tempfile
from pathlib import Path

from spec_kit_sdd import SpecKitSuite, SuiteDependencies

# Caller-supplied constitution principle ids (your project's non-negotiables).
suite = SpecKitSuite(constitution_principles=("P-1", "P-2", "P-3"))

with tempfile.TemporaryDirectory() as d:
    deps = SuiteDependencies(repo_root=Path(d))
    tenant = "tenant-A"

    # 1) spec.md — requires an Independent Test per user story.
    spec = suite.generate_spec(
        tenant,
        "user-export",
        user_stories=("As a user I can export my data so I have a backup.",),
        independent_tests=(
            "Call the export endpoint and verify a downloadable archive is returned.",
        ),
        dependencies=deps,
    )
    print(f"1. generate_spec       -> {spec.outcome:24} (spec {spec.spec_number})")
    spec_text = Path(spec.artifact_path).read_text()
    print(f"   spec.md has Independent Test header? {'**Independent Test**' in spec_text}")

    # 1b) a spec WITHOUT a paired Independent Test is refused by the gate.
    bad = suite.generate_spec(
        tenant, "no-test", user_stories=("story",), independent_tests=(), dependencies=deps
    )
    print(f"   spec w/o test          -> {bad.state} (gate fired? {not bad.independent_test_gate_active})")

    # 2) plan.md — REFUSES without a Constitution Check referencing a principle.
    refused = suite.generate_plan(tenant, spec.spec_number, dependencies=deps)
    print(f"2. plan (no const-check)-> {refused.state}")

    # 2b) plan.md succeeds once the Constitution Check references a principle.
    ok_plan = suite.generate_plan(
        tenant,
        spec.spec_number,
        constitution_check="Honors P-1: no cross-tenant reads in the export path.",
        dependencies=deps,
    )
    print(f"   plan (with P-1)        -> {ok_plan.outcome} (refs {ok_plan.referenced_principles})")

    # 3) tasks.md — a migration without a reversibility marker is refused.
    no_marker = suite.generate_tasks(
        tenant,
        spec.spec_number,
        tasks=("Add export table",),
        referenced_migrations=(("001_export.sql", "CREATE TABLE export (id int);"),),
        dependencies=deps,
    )
    print(f"3. tasks (no -- DOWN:)  -> {no_marker.state}")

    with_marker = suite.generate_tasks(
        tenant,
        spec.spec_number,
        tasks=("Add export table",),
        referenced_migrations=(
            ("001_export.sql", "-- forward-only: irreversible\nCREATE TABLE export (id int);"),
        ),
        dependencies=deps,
    )
    print(f"   tasks (with marker)    -> {with_marker.outcome} (verified {with_marker.migrations_referenced})")

    # 4) analyze the chain.
    analysis = suite.analyze_spec_chain(tenant, spec.spec_number, dependencies=deps)
    print(f"4. analyze_spec_chain  -> present={list(analysis.artifacts_present)}")
    print(f"   inconsistencies: {analysis.inconsistencies_found}")
