---
name: spec-contracts
description: Create a contracts/README.md for a feature. Documents every interface boundary the feature exposes or depends on — function signatures, API routes, data schemas, event shapes. The contract is the integration promise; it exists before implementation begins.
user_invocable: true
args: spec-number
---

# Spec-Contracts

Create the `contracts/` directory and its `README.md`. Contracts are the explicit interface promises between components — they exist so two engineers (or an engineer and an agent) can build different sides of a boundary simultaneously without drift.

## When to invoke

- After plan.md is complete, before implementation begins.
- When a feature exposes or consumes: API routes, function interfaces, data schemas, event payloads.
- When two components will be built in parallel (parallel tasks always imply a contract boundary).
- Syntax: `/spec-contracts <spec-number>`.

## What belongs in contracts/

| Contract type | What to document | Triggers when... |
|---|---|---|
| **Function interface** | Signature (params + types + return) + description | A parallel task pair shares a call boundary |
| **API route** | Method + path + request schema + response schema + error codes | The plan names a route |
| **Data schema** | Table definition (simplified) + index + access-control requirement | A migration is in the plan |
| **Event / message payload** | JSON shape + required + optional fields | An event is emitted or consumed |

## Workflow

### Step 1: Read plan.md

Extract all files created/modified, all parallel-marker pairs (integration boundaries), and any data-flow section.

### Step 2: Identify contract boundaries

For each pair of components that must agree on a shape, write one contract entry. Ask: "If component A changes its output, would component B break?" → write a contract. "Is this a write-once boundary?" → note it explicitly.

### Step 3: Write each contract

Use a per-type template:
```
### `function_name(param: Type) -> ReturnType`
File: `path/to/module.py`
- param: [description + constraints]
- Returns: [shape]
- Raises: [exceptions]
- Invariant: [any guarantee that must hold]
```

### Step 4: Generate

Call `generate_contracts(tenant_id, spec_number, invariants=(…))`. Writes `specs/<NNN>-<feature>/contracts/README.md`.

## Relationship to spec-analyze

When `/spec-analyze` runs the contracts axis, it reads this file and checks each contract signature against the codebase. Keep contracts accurate — a stale contract is worse than none, because it produces a false pass.
