"""Persist/read shim for spec-kit invocation telemetry.

Records one row per generator/analyzer invocation (which artifact was emitted
or refused, whether each gate passed). Writes to a tenant-scoped tier-3 table
when a DB handle is injected; otherwise degrades open to a workspace JSONL
ledger so the read accessor stays non-degraded in tests. Persistence is SAFE:
write failures never raise out of the persist method (a telemetry-write failure
must not crash the caller's flow); read failures degrade open to the JSONL
ledger. The table name, workspace directory, and ledger filename are all
caller-configurable.

The substrate invariant: this shim writes audit rows only. The gates
themselves (Constitution Check / Independent Test / Migration Reversibility /
Spec Chain Completeness) are enforced at the generator layer (see
``suite_service``); their pass/fail state is mirrored here into 4 boolean
columns at the audit boundary.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional


# Default tier-3 table name + workspace ledger location. All overridable per
# ``SpecKitInvocationsPersistence(...)``.
DEFAULT_TABLE_NAME = "spec_kit_invocations"
DEFAULT_LEDGER_NAME = "spec_kit_invocations.jsonl"


def _spec_kit_invocations_row_to_dict(row: Any) -> "dict[str, Any]":
    """Normalize a ``spec_kit_invocations`` DB row into a dict.

    JSONB-parse + datetime-isoformat + None-safe over the positional column
    list selected in ``_read_recent_spec_kit_invocations_db``.
    """
    def _maybe_load(v: Any) -> Any:
        if isinstance(v, (dict, list)):
            return v
        if isinstance(v, (bytes, bytearray)):
            try:
                return json.loads(v.decode("utf-8"))
            except Exception:
                return v
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return v
        return v

    def _maybe_iso(v: Any) -> Any:
        if hasattr(v, "isoformat"):
            try:
                return v.isoformat()
            except Exception:
                return str(v)
        return v

    if not row:
        return {}
    # Positional unpack — matches the SELECT column list in
    # _read_recent_spec_kit_invocations_db
    (
        spec_kit_invocation_id,
        tenant_id,
        operation,
        spec_number,
        spec_feature_name,
        artifact_kind,
        artifact_path,
        gate_pass,
        constitution_check_pass,
        independent_test_present,
        migration_reversibility_declared,
        duration_ms,
        invocation_payload,
        result_payload,
        outcome,
        processing_errors,
        reasoning,
        provenance_tags,
        trace_id,
        created_at,
    ) = row
    return {
        "spec_kit_invocation_id": (
            str(spec_kit_invocation_id) if spec_kit_invocation_id is not None else None
        ),
        "tenant_id": str(tenant_id) if tenant_id is not None else None,
        "operation": operation,
        "spec_number": int(spec_number) if spec_number is not None else None,
        "spec_feature_name": spec_feature_name,
        "artifact_kind": artifact_kind,
        "artifact_path": artifact_path,
        "gate_pass": bool(gate_pass) if gate_pass is not None else True,
        "constitution_check_pass": bool(constitution_check_pass) if constitution_check_pass is not None else True,
        "independent_test_present": bool(independent_test_present) if independent_test_present is not None else True,
        "migration_reversibility_declared": bool(migration_reversibility_declared) if migration_reversibility_declared is not None else True,
        "duration_ms": int(duration_ms) if duration_ms is not None else None,
        "invocation_payload": _maybe_load(invocation_payload) or {},
        "result_payload": _maybe_load(result_payload) or {},
        "outcome": outcome,
        "processing_errors": _maybe_load(processing_errors) or [],
        "reasoning": _maybe_load(reasoning) or {},
        "provenance_tags": _maybe_load(provenance_tags) or {},
        "trace_id": trace_id,
        "created_at": _maybe_iso(created_at),
    }


# Canonical enums (mirror the table CHECKs).
VALID_OUTCOMES: "frozenset[str]" = frozenset(
    {
        "generated",
        "gate_failed",
        "failed",
        "deferred",
        "partial",
    }
)

VALID_OPERATIONS: "frozenset[str]" = frozenset(
    {
        "generate_constitution",
        "generate_spec",
        "generate_plan",
        "generate_tasks",
        "analyze_spec_chain",
        "generate_research",
        "generate_contracts",
        "generate_quickstart",
        "generate_threat_model",
        "generate_security_review",
        "generate_decision_record",
    }
)

VALID_ARTIFACT_KINDS: "frozenset[str]" = frozenset(
    {
        "constitution",
        "spec",
        "plan",
        "tasks",
        "research",
        "contracts",
        "quickstart",
        "analysis",
        "threat_model",
        "security_review",
        "decision_record",
    }
)


class SpecKitInvocationsPersistence:
    """Persist/read shim for spec-kit invocation telemetry.

    Construct with a ``tenant_id`` and an optional DB handle. The shim:
      - ``_persist_spec_kit_invocation_db()`` writes to the tier-3 table when
        ``db`` exposes ``connection()`` (the canonical ``DBPersistence`` shape);
        otherwise falls through to a workspace JSONL ledger so a read accessor
        stays non-degraded against in-process tests.
      - ``_read_recent_spec_kit_invocations_db()`` queries tier-3 (under
        ``SET LOCAL app.current_tenant_id`` so row-level access control
        enforces tenant scope) when ``db`` is wired; falls through to the
        workspace ledger otherwise.

    All persistence operations are SAFE: write failures NEVER raise out of
    ``_persist_spec_kit_invocation_db``; read failures degrade open to the
    workspace ledger.
    """

    def __init__(
        self,
        tenant_id: str,
        db: Any = None,
        *,
        trace_id: Optional[str] = None,
        logger: Optional[logging.Logger] = None,
        table_name: str = DEFAULT_TABLE_NAME,
        workspace_dir: Optional[Path] = None,
        ledger_name: str = DEFAULT_LEDGER_NAME,
    ) -> None:
        # tenant_id is REQUIRED — invocations are per-tenant events scoped to
        # an authenticated session.
        self.tenant_id = tenant_id
        self.db = db
        self._construction_trace_id = trace_id
        self._invocation_session_id = f"sks-{uuid.uuid4().hex[:12]}"
        self._logger = logger or logging.getLogger(__name__)
        self.table_name = table_name
        # Workspace fallback directory — defaults to ``<cwd>/workspace``.
        self._workspace_dir = (
            Path(workspace_dir) if workspace_dir is not None
            else Path.cwd() / "workspace"
        )
        self._ledger_name = ledger_name

    @property
    def invocation_session_id(self) -> str:
        """Invocation-scoped id for cross-call correlation."""
        return self._invocation_session_id

    def _build_reasoning(
        self,
        *,
        operation: str,
        spec_number: Optional[int],
        spec_feature_name: Optional[str],
        artifact_kind: str,
        artifact_path: Optional[str],
        gate_pass: bool,
        constitution_check_pass: bool,
        independent_test_present: bool,
        migration_reversibility_declared: bool,
        outcome: str,
        duration_ms: Optional[int],
        trace_id: Optional[str],
    ) -> "dict[str, Any]":
        """Construct the reasoning chain stamped on every persisted row.

        Every persisted row carries a 5-section reasoning chain so the row is
        auditable. claim/grounds/warrant are required by the DB CHECK;
        qualifier/rebuttal are idiomatic but optional.
        """
        return {
            "claim": (
                f"spec-kit {outcome} - "
                f"operation={operation}; "
                f"spec_number={spec_number}; "
                f"spec_feature_name={spec_feature_name}; "
                f"artifact_kind={artifact_kind}; "
                f"artifact_path={artifact_path}; "
                f"gate_pass={gate_pass}; "
                f"constitution_check_pass={constitution_check_pass}; "
                f"independent_test_present={independent_test_present}; "
                f"migration_reversibility_declared={migration_reversibility_declared}; "
                f"duration_ms={duration_ms}"
            ),
            "grounds": (
                f"operation={operation}; "
                f"spec_number={spec_number}; "
                f"spec_feature_name={spec_feature_name}; "
                f"artifact_kind={artifact_kind}; "
                f"artifact_path={artifact_path}; "
                f"gate_pass={gate_pass}; "
                f"constitution_check_pass={constitution_check_pass}; "
                f"independent_test_present={independent_test_present}; "
                f"migration_reversibility_declared={migration_reversibility_declared}; "
                f"outcome={outcome}"
            ),
            "warrant": (
                "This persistence row is the per-invocation audit-only "
                "artifact written for a spec-kit generator/analyzer "
                "invocation. The gates (Constitution Check / Independent "
                "Test / Migration Reversibility / Spec Chain Completeness) "
                "are enforced at the generator layer (Protocol shape + "
                "structural absence + artifact-generation-boundary "
                "validation); their pass/fail state is mirrored here into 4 "
                "boolean columns at the audit boundary "
                "(constitution_check_pass / independent_test_present / "
                "migration_reversibility_declared / gate_pass). The substrate "
                "invariant is the Protocol + wrapper enforcement + schema-"
                "level allow-list CHECKs, NOT this audit row. The row never "
                "mutates any upstream state."
            ),
            "qualifier": (
                f"trace_id={trace_id or 'n/a'}; "
                f"invocation_session_id={self._invocation_session_id}; "
                f"operation={operation}; "
                f"spec_number={spec_number}; "
                f"artifact_kind={artifact_kind}; "
                f"gate_pass={gate_pass}; "
                f"constitution_check_pass={constitution_check_pass}; "
                f"independent_test_present={independent_test_present}; "
                f"migration_reversibility_declared={migration_reversibility_declared}"
            ),
            "rebuttal": (
                "If a generator's Constitution Check gate refuses (plan.md "
                "missing the Constitution Check section), the row is "
                "persisted with outcome='gate_failed' + "
                "constitution_check_pass=False + gate_pass=False. If the "
                "Independent Test gate refuses (spec.md missing the "
                "Independent Test section), the row is persisted with "
                "outcome='gate_failed' + independent_test_present=False + "
                "gate_pass=False. If the Migration Reversibility gate refuses "
                "(a referenced migration lacks -- forward-only: or -- DOWN:), "
                "the row is persisted with outcome='gate_failed' + "
                "migration_reversibility_declared=False + gate_pass=False. If "
                "the schema-level CHECKs reject the row (operation not in the "
                "operation allow-list, artifact_kind not in the artifact_kind "
                "allow-list, outcome not in the outcome enum), the row is NOT "
                "persisted at the DB layer; the persist helper logs the "
                "violation + falls back to the workspace ledger. The same "
                "tenant can have many rows over time (one per generate_* or "
                "analyze_* invocation); consumers filter newest-first per "
                "(tenant_id, operation) for a per-generator timeline, or per "
                "(tenant_id, spec_number) for cross-artifact spec-chain "
                "assembly."
            ),
        }

    def _build_provenance_tags(
        self,
        *,
        outcome: str,
        operation: str,
        artifact_kind: str,
        gate_pass: bool,
    ) -> "dict[str, Any]":
        """Construct the 4-dimension provenance tag block for a row.

        Uncertainty band:
          - high: outcome='failed' (caller must investigate)
          - high: outcome='gate_failed' (a gate fired — artifact-integrity
                  issue requiring review)
          - medium: outcome='partial' (some artifacts emitted; some refused)
          - low: outcome='generated' AND gate_pass=True (clean invocation)
          - low: outcome='deferred' (validation suppression)
          - medium fall-through: edge cases
        """
        if outcome == "failed":
            uncertainty = "high"
        elif outcome == "gate_failed":
            uncertainty = "high"
        elif outcome == "partial":
            uncertainty = "medium"
        elif outcome == "generated" and gate_pass:
            uncertainty = "low"
        elif outcome == "deferred":
            uncertainty = "low"
        else:
            uncertainty = "medium"
        return {
            # scope='tenant' — invocations are per-tenant events.
            "scope": "tenant",
            "signal_type": "spec_kit_invocation",
            "attribution": "spec_kit_suite",
            "uncertainty": uncertainty,
        }

    def _persist_spec_kit_invocation_db(
        self,
        *,
        operation: str = "generate_spec",
        spec_number: Optional[int] = None,
        spec_feature_name: Optional[str] = None,
        artifact_kind: str = "spec",
        artifact_path: Optional[str] = None,
        gate_pass: bool = True,
        constitution_check_pass: bool = True,
        independent_test_present: bool = True,
        migration_reversibility_declared: bool = True,
        duration_ms: Optional[int] = None,
        outcome: str = "generated",
        invocation_payload: "Optional[dict[str, Any]]" = None,
        result_payload: "Optional[dict[str, Any]]" = None,
        processing_errors: "Optional[List[dict[str, Any]]]" = None,
        trace_id: Optional[str] = None,
    ) -> Optional[str]:
        """Persist a spec-kit invocation row to the tier-3 table.

        Behavior:
          - If ``self.db`` exposes a ``connection()`` context manager, execute
            the INSERT inside a transaction and return the new row's
            ``spec_kit_invocation_id``.
          - If ``self.db`` is None, fall back to a workspace JSONL ledger so
            the read accessor stays non-degraded against in-process tests.
          - Any DB exception falls back to the workspace ledger AND logs a
            warning — write failures NEVER raise out of this method.

        Enum coercion (substrate-discipline floor):
          - outcome must be in the outcome enum; coerce to 'failed' + log.
          - operation must be in the operation allow-list; coerce to
            'generate_spec' + log.
          - artifact_kind must be in the artifact_kind allow-list; coerce to
            'spec' + log.
          - duration_ms must be >= 0 when not None; coerce to None + log.
          - spec_number must be >= 0 when not None; coerce to None + log.

        Returns the persisted row's ``spec_kit_invocation_id`` (UUID string)
        on DB success, or a synthesized workspace id (``ws-<uuid>``) on
        fallback. Returns None only on catastrophic JSON write failure.
        """
        tid = self.tenant_id or "default"
        invocation_payload = dict(
            invocation_payload
            or {"invocation_session_id": self._invocation_session_id}
        )
        result_payload = dict(result_payload or {})
        processing_errors = list(processing_errors or [])
        effective_trace_id = trace_id or self._construction_trace_id

        # outcome must be in the outcome enum.
        if outcome not in VALID_OUTCOMES:
            self._logger.warning(
                "%s invalid outcome=%r; coercing to 'failed'",
                self.table_name,
                outcome,
            )
            processing_errors.append({
                "kind": "InvalidOutcome",
                "message": (
                    f"outcome={outcome!r} not in {sorted(VALID_OUTCOMES)}; "
                    f"coerced to 'failed'"
                ),
                "original_outcome": outcome,
            })
            outcome = "failed"

        # operation must be in the operation allow-list.
        if operation not in VALID_OPERATIONS:
            self._logger.warning(
                "%s invalid operation=%r; coercing to 'generate_spec'",
                self.table_name,
                operation,
            )
            processing_errors.append({
                "kind": "InvalidOperation",
                "message": (
                    f"operation={operation!r} not in {sorted(VALID_OPERATIONS)}; "
                    f"coerced to 'generate_spec'"
                ),
                "original_operation": operation,
            })
            operation = "generate_spec"

        # artifact_kind must be in the artifact_kind allow-list.
        if artifact_kind not in VALID_ARTIFACT_KINDS:
            self._logger.warning(
                "%s invalid artifact_kind=%r; coercing to 'spec'",
                self.table_name,
                artifact_kind,
            )
            processing_errors.append({
                "kind": "InvalidArtifactKind",
                "message": (
                    f"artifact_kind={artifact_kind!r} not in {sorted(VALID_ARTIFACT_KINDS)}; "
                    f"coerced to 'spec'"
                ),
                "original_artifact_kind": artifact_kind,
            })
            artifact_kind = "spec"

        # spec_number must be >= 0 when not None.
        if spec_number is not None:
            try:
                spec_number = int(spec_number)
            except (TypeError, ValueError):
                spec_number = None
            if spec_number is not None and spec_number < 0:
                self._logger.warning(
                    "%s negative spec_number=%r; coercing to None",
                    self.table_name,
                    spec_number,
                )
                processing_errors.append({
                    "kind": "InvalidSpecNumber",
                    "message": f"spec_number={spec_number} must be >= 0; coerced to None",
                    "original_spec_number": spec_number,
                })
                spec_number = None

        # duration_ms must be >= 0 when not None.
        if duration_ms is not None:
            try:
                duration_ms = int(duration_ms)
            except (TypeError, ValueError):
                duration_ms = None
            if duration_ms is not None and duration_ms < 0:
                self._logger.warning(
                    "%s negative duration_ms=%r; coercing to None",
                    self.table_name,
                    duration_ms,
                )
                processing_errors.append({
                    "kind": "InvalidDurationMs",
                    "message": f"duration_ms={duration_ms} must be >= 0; coerced to None",
                    "original_duration_ms": duration_ms,
                })
                duration_ms = None

        gate_pass = bool(gate_pass)
        constitution_check_pass = bool(constitution_check_pass)
        independent_test_present = bool(independent_test_present)
        migration_reversibility_declared = bool(migration_reversibility_declared)

        reasoning = self._build_reasoning(
            operation=operation,
            spec_number=spec_number,
            spec_feature_name=spec_feature_name,
            artifact_kind=artifact_kind,
            artifact_path=artifact_path,
            gate_pass=gate_pass,
            constitution_check_pass=constitution_check_pass,
            independent_test_present=independent_test_present,
            migration_reversibility_declared=migration_reversibility_declared,
            outcome=outcome,
            duration_ms=duration_ms,
            trace_id=effective_trace_id,
        )
        provenance_tags = self._build_provenance_tags(
            outcome=outcome,
            operation=operation,
            artifact_kind=artifact_kind,
            gate_pass=gate_pass,
        )

        # DB-backed write path (canonical when a DB handle is wired)
        db = getattr(self, "db", None)
        if db is not None and hasattr(db, "connection"):
            try:
                with db.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO {table} (
                                tenant_id, operation, spec_number,
                                spec_feature_name, artifact_kind, artifact_path,
                                gate_pass, constitution_check_pass,
                                independent_test_present,
                                migration_reversibility_declared,
                                duration_ms, invocation_payload, result_payload,
                                outcome, processing_errors, reasoning, provenance_tags,
                                trace_id
                            ) VALUES (
                                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                                %s, %s, %s, %s, %s, %s, %s, %s
                            )
                            RETURNING spec_kit_invocation_id::text
                            """.format(table=self.table_name),
                            (
                                tid,
                                operation,
                                spec_number,
                                spec_feature_name,
                                artifact_kind,
                                artifact_path,
                                gate_pass,
                                constitution_check_pass,
                                independent_test_present,
                                migration_reversibility_declared,
                                duration_ms,
                                json.dumps(invocation_payload),
                                json.dumps(result_payload),
                                outcome,
                                json.dumps(processing_errors),
                                json.dumps(reasoning),
                                json.dumps(provenance_tags),
                                effective_trace_id,
                            ),
                        )
                        row = cur.fetchone()
                        new_id = row[0] if row else None
                        return new_id
            except Exception as exc:  # noqa: BLE001
                self._logger.warning(
                    "%s DB persist failed (%s); falling back to workspace ledger",
                    self.table_name,
                    exc,
                )
                # fall through to workspace fallback

        # Workspace JSON fallback (dev/test without DB)
        return self._persist_spec_kit_invocation_workspace_fallback(
            operation=operation,
            spec_number=spec_number,
            spec_feature_name=spec_feature_name,
            artifact_kind=artifact_kind,
            artifact_path=artifact_path,
            gate_pass=gate_pass,
            constitution_check_pass=constitution_check_pass,
            independent_test_present=independent_test_present,
            migration_reversibility_declared=migration_reversibility_declared,
            duration_ms=duration_ms,
            outcome=outcome,
            invocation_payload=invocation_payload,
            result_payload=result_payload,
            processing_errors=processing_errors,
            reasoning=reasoning,
            provenance_tags=provenance_tags,
            trace_id=effective_trace_id,
        )

    def _persist_spec_kit_invocation_workspace_fallback(
        self,
        *,
        operation: str,
        spec_number: Optional[int],
        spec_feature_name: Optional[str],
        artifact_kind: str,
        artifact_path: Optional[str],
        gate_pass: bool,
        constitution_check_pass: bool,
        independent_test_present: bool,
        migration_reversibility_declared: bool,
        duration_ms: Optional[int],
        outcome: str,
        invocation_payload: "dict[str, Any]",
        result_payload: "dict[str, Any]",
        processing_errors: "List[dict[str, Any]]",
        reasoning: "dict[str, Any]",
        provenance_tags: "dict[str, Any]",
        trace_id: Optional[str],
    ) -> Optional[str]:
        """Append an invocation row to the workspace JSONL ledger.

        One row per line; JSONL keeps the file append-friendly without
        rewriting the whole file on each invocation.

        Returns ``ws-<uuid>`` on success, ``None`` on JSON write failure.
        """
        try:
            workspace_dir = self._workspace_dir
            workspace_dir.mkdir(parents=True, exist_ok=True)
            ledger_path = workspace_dir / self._ledger_name
            ws_id = f"ws-{uuid.uuid4().hex[:12]}"

            row = {
                "spec_kit_invocation_id": ws_id,
                "tenant_id": self.tenant_id or "default",
                "operation": operation,
                "spec_number": spec_number,
                "spec_feature_name": spec_feature_name,
                "artifact_kind": artifact_kind,
                "artifact_path": artifact_path,
                "gate_pass": gate_pass,
                "constitution_check_pass": constitution_check_pass,
                "independent_test_present": independent_test_present,
                "migration_reversibility_declared": migration_reversibility_declared,
                "duration_ms": duration_ms,
                "invocation_payload": invocation_payload,
                "result_payload": result_payload,
                "outcome": outcome,
                "processing_errors": processing_errors,
                "reasoning": reasoning,
                "provenance_tags": provenance_tags,
                "trace_id": trace_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "workspace_fallback",
            }
            with ledger_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")
            return ws_id
        except Exception as exc:  # noqa: BLE001 - defensive
            self._logger.warning(
                "%s workspace fallback write failed: %s", self.table_name, exc
            )
            return None

    def _read_recent_spec_kit_invocations_db(
        self,
        tenant_id: str,
        *,
        limit: int = 10,
        operation: Optional[str] = None,
        spec_number: Optional[int] = None,
    ) -> "List[dict[str, Any]]":
        """Read recent invocation rows for a tenant.

        Optional ``operation`` filter (a per-generator discriminator within a
        tenant) + optional ``spec_number`` filter (cross-artifact spec-chain
        assembly discriminator).

        Routing:
          - If ``self.db`` exposes ``connection()``, query the tier-3 table
            under ``SET LOCAL app.current_tenant_id`` so row-level access
            control enforces scope.
          - If ``self.db`` is None, read from the workspace JSONL ledger
            (filtered to the given tenant_id).
          - Any DB exception falls through to the workspace ledger.

        Returns a newest-first list of row dicts (at most ``limit``).
        """
        if not tenant_id:
            return []
        effective_limit = max(1, min(int(limit or 10), 100))

        db = getattr(self, "db", None)
        if db is not None and hasattr(db, "connection"):
            try:
                with db.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT set_config('app.current_tenant_id', %s, true)",
                            (tenant_id,),
                        )
                        select_cols = """
                            SELECT spec_kit_invocation_id::text, tenant_id::text,
                                   operation, spec_number, spec_feature_name,
                                   artifact_kind, artifact_path,
                                   gate_pass, constitution_check_pass,
                                   independent_test_present,
                                   migration_reversibility_declared,
                                   duration_ms, invocation_payload, result_payload,
                                   outcome, processing_errors, reasoning, provenance_tags,
                                   trace_id, created_at
                            FROM {table}
                        """.format(table=self.table_name)
                        where_clauses = ["tenant_id = %s"]
                        params: List[Any] = [tenant_id]
                        if operation is not None:
                            where_clauses.append("operation = %s")
                            params.append(operation)
                        if spec_number is not None:
                            where_clauses.append("spec_number = %s")
                            params.append(spec_number)
                        params.append(effective_limit)
                        cur.execute(
                            select_cols
                            + " WHERE "
                            + " AND ".join(where_clauses)
                            + " ORDER BY created_at DESC LIMIT %s",
                            tuple(params),
                        )
                        rows = cur.fetchall() or []
                        out: List[dict[str, Any]] = []
                        for r in rows:
                            out.append(_spec_kit_invocations_row_to_dict(r))
                        return out
            except Exception as exc:  # noqa: BLE001
                self._logger.warning(
                    "%s DB read failed (%s); falling back to workspace ledger",
                    self.table_name,
                    exc,
                )
                # fall through to workspace fallback

        # Workspace JSONL fallback
        return self._read_recent_spec_kit_invocations_workspace(
            tenant_id=tenant_id,
            limit=effective_limit,
            operation=operation,
            spec_number=spec_number,
        )

    def _read_recent_spec_kit_invocations_workspace(
        self,
        *,
        tenant_id: str,
        limit: int,
        operation: Optional[str] = None,
        spec_number: Optional[int] = None,
    ) -> "List[dict[str, Any]]":
        """Read recent rows from the workspace JSONL ledger (fallback path)."""
        try:
            ledger_path = self._workspace_dir / self._ledger_name
            if not ledger_path.exists():
                return []

            rows: List[dict[str, Any]] = []
            with ledger_path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        row = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if row.get("tenant_id") != tenant_id:
                        continue
                    if operation is not None and row.get("operation") != operation:
                        continue
                    if spec_number is not None and row.get("spec_number") != spec_number:
                        continue
                    rows.append(row)
            # Newest-first (file is append-only chronological)
            rows.reverse()
            return rows[:limit]
        except Exception as exc:  # noqa: BLE001 - defensive
            self._logger.warning(
                "%s workspace read failed: %s", self.table_name, exc
            )
            return []


__all__ = [
    "SpecKitInvocationsPersistence",
    "_spec_kit_invocations_row_to_dict",
    "VALID_OUTCOMES",
    "VALID_OPERATIONS",
    "VALID_ARTIFACT_KINDS",
    "DEFAULT_TABLE_NAME",
    "DEFAULT_LEDGER_NAME",
]
