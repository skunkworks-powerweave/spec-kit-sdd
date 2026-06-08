"""Unit tests for the spec-kit invocation persistence shim.

Exercises the degrade-open workspace-JSONL path (no DB handle), enum coercion,
the reasoning + provenance stamps, the read-back filters, and a fake-DB path.
Stdlib only — runs on 3.9.
"""

import json
from pathlib import Path

import pytest

from spec_kit_sdd.persistence import (
    VALID_ARTIFACT_KINDS,
    VALID_OPERATIONS,
    VALID_OUTCOMES,
    SpecKitInvocationsPersistence,
)


@pytest.fixture()
def store(tmp_path):
    return SpecKitInvocationsPersistence("tenant-A", workspace_dir=tmp_path / "workspace")


def test_persist_no_db_writes_jsonl_and_returns_ws_id(store, tmp_path):
    new_id = store._persist_spec_kit_invocation_db(
        operation="generate_spec",
        spec_number=12,
        artifact_kind="spec",
        artifact_path="specs/012-x/spec.md",
        outcome="generated",
    )
    assert new_id is not None
    assert new_id.startswith("ws-")
    ledger = tmp_path / "workspace" / "spec_kit_invocations.jsonl"
    assert ledger.exists()
    row = json.loads(ledger.read_text().splitlines()[0])
    assert row["tenant_id"] == "tenant-A"
    assert row["operation"] == "generate_spec"
    assert row["source"] == "workspace_fallback"
    # Reasoning chain + provenance tags are stamped on every row.
    assert set(row["reasoning"]) >= {"claim", "grounds", "warrant"}
    assert row["provenance_tags"]["scope"] == "tenant"
    assert row["provenance_tags"]["uncertainty"] == "low"  # generated + gate_pass


def test_read_back_round_trips_and_filters(store):
    store._persist_spec_kit_invocation_db(operation="generate_spec", spec_number=1, outcome="generated")
    store._persist_spec_kit_invocation_db(operation="generate_plan", spec_number=1, artifact_kind="plan", outcome="generated")
    store._persist_spec_kit_invocation_db(operation="generate_plan", spec_number=2, artifact_kind="plan", outcome="generated")

    rows = store._read_recent_spec_kit_invocations_db("tenant-A")
    assert len(rows) == 3
    # Newest-first.
    assert rows[0]["spec_number"] == 2

    only_plans = store._read_recent_spec_kit_invocations_db("tenant-A", operation="generate_plan")
    assert len(only_plans) == 2

    spec_one = store._read_recent_spec_kit_invocations_db("tenant-A", spec_number=1)
    assert len(spec_one) == 2


def test_read_back_isolates_by_tenant(tmp_path):
    ws = tmp_path / "workspace"
    a = SpecKitInvocationsPersistence("tenant-A", workspace_dir=ws)
    b = SpecKitInvocationsPersistence("tenant-B", workspace_dir=ws)
    a._persist_spec_kit_invocation_db(operation="generate_spec", outcome="generated")
    b._persist_spec_kit_invocation_db(operation="generate_spec", outcome="generated")
    # Both share the same ledger file but read-back is tenant-filtered.
    assert len(a._read_recent_spec_kit_invocations_db("tenant-A")) == 1
    assert len(b._read_recent_spec_kit_invocations_db("tenant-B")) == 1


def test_invalid_outcome_is_coerced_and_logged(store):
    store._persist_spec_kit_invocation_db(operation="generate_spec", outcome="bogus")
    rows = store._read_recent_spec_kit_invocations_db("tenant-A")
    assert rows[0]["outcome"] == "failed"
    assert any(e["kind"] == "InvalidOutcome" for e in rows[0]["processing_errors"])


def test_invalid_operation_and_artifact_kind_coerced(store):
    store._persist_spec_kit_invocation_db(operation="nope", artifact_kind="weird", outcome="generated")
    rows = store._read_recent_spec_kit_invocations_db("tenant-A")
    assert rows[0]["operation"] == "generate_spec"
    assert rows[0]["artifact_kind"] == "spec"
    kinds = {e["kind"] for e in rows[0]["processing_errors"]}
    assert {"InvalidOperation", "InvalidArtifactKind"} <= kinds


def test_negative_durations_and_spec_numbers_coerced(store):
    store._persist_spec_kit_invocation_db(
        operation="generate_spec", spec_number=-3, duration_ms=-5, outcome="generated"
    )
    rows = store._read_recent_spec_kit_invocations_db("tenant-A")
    assert rows[0]["spec_number"] is None
    assert rows[0]["duration_ms"] is None


def test_gate_failed_outcome_marks_high_uncertainty(store):
    store._persist_spec_kit_invocation_db(
        operation="generate_plan",
        artifact_kind="plan",
        outcome="gate_failed",
        gate_pass=False,
        constitution_check_pass=False,
    )
    rows = store._read_recent_spec_kit_invocations_db("tenant-A")
    assert rows[0]["provenance_tags"]["uncertainty"] == "high"
    assert rows[0]["gate_pass"] is False


def test_empty_tenant_read_returns_empty(store):
    assert store._read_recent_spec_kit_invocations_db("") == []


def test_custom_table_name_and_ledger(tmp_path):
    store = SpecKitInvocationsPersistence(
        "t",
        workspace_dir=tmp_path / "ws",
        table_name="my_invocations",
        ledger_name="custom.jsonl",
    )
    assert store.table_name == "my_invocations"
    store._persist_spec_kit_invocation_db(operation="generate_spec", outcome="generated")
    assert (tmp_path / "ws" / "custom.jsonl").exists()


def test_vocabularies_present():
    assert "generated" in VALID_OUTCOMES
    assert "gate_failed" in VALID_OUTCOMES
    assert "generate_decision_record" in VALID_OPERATIONS
    assert "threat_model" in VALID_ARTIFACT_KINDS


# ── fake-DB path: prove the INSERT/SELECT branch is exercised ────────────────


class _FakeCursor:
    def __init__(self, store):
        self._store = store
        self._last = None

    def execute(self, sql, params=None):
        sql_norm = " ".join(sql.split())
        if sql_norm.startswith("INSERT INTO"):
            self._store["rows"].append(params)
            self._last = ("db-id-{}".format(len(self._store["rows"])),)
        elif "set_config" in sql_norm:
            self._last = None
        elif sql_norm.startswith("SELECT"):
            # Return the stored rows shaped like the 20-column SELECT.
            self._store["selected"] = list(self._store["rows"])
            self._last = None

    def fetchone(self):
        return self._last

    def fetchall(self):
        return []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FakeConn:
    def __init__(self, store):
        self._store = store

    def cursor(self):
        return _FakeCursor(self._store)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FakeDB:
    def __init__(self):
        self.store = {"rows": [], "selected": []}

    def connection(self):
        return _FakeConn(self.store)


def test_persist_uses_db_when_connection_available(tmp_path):
    db = _FakeDB()
    store = SpecKitInvocationsPersistence("tenant-A", db=db, workspace_dir=tmp_path / "ws")
    new_id = store._persist_spec_kit_invocation_db(operation="generate_spec", outcome="generated")
    # The DB INSERT branch ran and returned the RETURNING value (db-id-*),
    # not the workspace ws- id.
    assert new_id == "db-id-1"
    assert len(db.store["rows"]) == 1
    # No JSONL written when the DB path succeeds.
    assert not (tmp_path / "ws" / "spec_kit_invocations.jsonl").exists()


def test_db_failure_degrades_open_to_jsonl(tmp_path):
    class _BoomDB:
        def connection(self):
            raise RuntimeError("db down")

    store = SpecKitInvocationsPersistence("tenant-A", db=_BoomDB(), workspace_dir=tmp_path / "ws")
    new_id = store._persist_spec_kit_invocation_db(operation="generate_spec", outcome="generated")
    # Write failure never raises; it degrades open to the workspace ledger.
    assert new_id.startswith("ws-")
    assert (tmp_path / "ws" / "spec_kit_invocations.jsonl").exists()
