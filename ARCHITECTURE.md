# Architecture

`spec-kit-sdd` is a **gate-enforced artifact suite**: a set of generators that each follow the same shape — *validate input → enforce the gate(s) → render the template → self-verify the rendered output → write under `specs/` → return a frozen observability result*. The novel part is that the gate is *inside* the generator, and the generator self-verifies what it just rendered before writing it.

## Module map

| Module | Responsibility |
|--------|----------------|
| `spec_kit_sdd/suite_service.py` | `SpecKitSuite` (the 10 generators + 1 analyzer), the `SpecKitSuiteService` Protocol, the result dataclasses, the gate helpers (`_independent_test_present`, `_constitution_check_present`, `_migration_reversibility_declared`), and the template builders. |
| `spec_kit_sdd/persistence.py` | `SpecKitInvocationsPersistence` — degrade-open audit shim (tier-3 table when a DB handle is injected; workspace JSONL otherwise) + enum coercion + the reasoning/provenance stamps. |
| `spec_kit_sdd/__init__.py` | Public API surface + `__version__`. |
| `skills/*/SKILL.md` | One operator-facing skill per generator + the analyzer. |

## The generator flow (the hot path)

```
generate_X(tenant_id, ..., dependencies?)
   │
   ├─ 1. validate input            ── tenant_id / feature_name / spec_number / status
   │        └─ invalid ⇒ state="InvalidSuiteInput" (refuse, no write) ──────────────────┐
   │                                                                                      │
   ├─ 2. enforce the gate(s) for X                                                        │
   │        ├─ generate_spec  : every user story has a paired Independent Test ──────────┤
   │        ├─ generate_plan  : Constitution Check references ≥1 caller principle ───────┤
   │        ├─ generate_tasks : every referenced migration declares reversibility ───────┤
   │        ├─ threat/sec/adr : a source spec.md exists                                  │
   │        ├─ sec/adr        : verbatim sign-off ≥50 chars + owner/reviewer ────────────┤
   │        └─ adr            : status ∈ {proposed,accepted,superseded,deprecated} ──────┤
   │        └─ violated ⇒ state="<Gate>Violation", gate_active=False (refuse) ───────────┤
   │                                                                                      │
   ├─ 3. render the template (constitution/spec/plan/tasks/…)                             │
   │                                                                                      │
   ├─ 4. SELF-VERIFY the rendered body                                                    │
   │        ├─ spec : body contains an Independent Test header marker ───────────────────┤
   │        └─ plan : body contains a ## Constitution Check header ──────────────────────┤
   │        └─ failed ⇒ state="<Gate>Violation" (refuse — generator caught itself) ──────┤
   │                                                                                      │
   ├─ 5. write to specs/NNN-feature/<artifact>  (unless dry_run)                          │
   │                                                                                      │
   └─ 6. return frozen result (state + outcome + reasoning + gate flags) ◄────────────────┘
```

Two properties make this a *gated suite* rather than a templating helper: **the gate precedes the render** (you cannot render an artifact that fails its gate), and **the generator self-verifies its own output** (step 4 — even a bug in the template that dropped a required header is caught before the file is written).

A note on the result shape (preserved from the source semantics): `state` is the precise discriminator (`SpecGenerated`, `IndependentTestGateViolation`, `InvalidSuiteInput`, …). `outcome` is the success-bucket field — it equals `state` for success states and collapses to `"Success"` for refusal states. **Branch on `state` for refusal detection.** Each result also carries per-gate `*_gate_active` flags that flip to `False` when that gate fires.

## Seams (injection points)

| Seam | How to use it |
|------|----------------|
| `SpecKitSuite(constitution_principles=...)` | Your project's constitution principle ids. A `generate_plan` Constitution Check must reference at least one of them. Defaults to a neutral `("P-1","P-2","P-3")`. |
| `SuiteDependencies(repo_root=...)` | Where `specs/` and `.specify/` live. Defaults to the package-relative ancestor; set it for tests or to target a real repo. |
| `SuiteDependencies(constitution_principles=...)` | Per-call override of the suite-level principle ids. |
| `SuiteDependencies(metrics_emitter=..., now=...)` | Reserved observability seams. |
| `SpecKitInvocationsPersistence(db=...)` | Inject any object with `connection()` (the `DBPersistence` shape) to write audit rows to a tier-3 table; omit it to degrade open to a workspace JSONL ledger. |
| `SpecKitInvocationsPersistence(table_name=..., workspace_dir=..., ledger_name=...)` | Point the audit shim at your own table / ledger location. |

## Design invariants

- **Gates are inside the generators** — there is no code path that renders + writes an artifact while skipping its gate, and every gated generator self-verifies the rendered body before writing.
- **Refusal is first-class, not exceptional** — a gate violation returns a normal frozen result with a violation `state` and `gate_active=False`; it is never raised into a path the caller can accidentally swallow. (The named exceptions exist for callers who prefer to gate explicitly.)
- **Forbidden methods are absent from the Protocol** — `SpecKitSuiteService` declares 11 safe methods and 0 of the 12 bypass methods; a type checker rejects any consumer that tries to bind one.
- **The audit shim never crashes the caller** — a telemetry-write failure degrades open to the JSONL ledger; it never raises out of `_persist_spec_kit_invocation_db`.
- **Offline-exercisable** — zero third-party deps; the full flow (including the audit shim's degrade-open path) runs in-process. See the tests.
