# The moat: spec discipline as an enforced contract, not a habit

## The problem

Everyone agrees on the order — spec before plan, plan before tasks, threat model before ship, a decision record when you make a hard call. And everyone's process erodes the same way: the discipline lives in a wiki, the templates live in a folder nobody opens, and the first deadline produces a plan with no constitution check, a spec with a user story and no way to test it, and a migration that quietly can't be rolled back. By the time an audit or an incident asks "where's the spec for this, and did anyone verify the security checklist?", the honest answer is "we meant to."

## The structural advantage

`spec-kit-sdd` makes the discipline a **property of the generator**, not a property of the person using it:

- **You cannot generate a spec without an Independent Test per user story.** `generate_spec` refuses the chain, then self-verifies the rendered body carries the header before writing — a template bug that dropped it is caught, not shipped.
- **You cannot generate a plan that skips the constitution check.** `generate_plan` refuses unless the Constitution Check references at least one of *your* constitution principle ids, and self-verifies the `## Constitution Check` header in the rendered body.
- **You cannot tell a tasks file a migration is fine if it isn't reversible.** `generate_tasks` reads each referenced migration and refuses any that lacks `-- forward-only:` or `-- DOWN:`.
- **You cannot ship a security review or a decision record without someone's words.** Both refuse without a substantive (≥50-char) verbatim sign-off and a named owner — and the ADR refuses any status outside `proposed/accepted/superseded/deprecated`, so supersession is a new record, never a silent in-place edit.
- **You cannot bind a bypass.** The `SpecKitSuiteService` Protocol declares 11 safe methods and structurally absents 12 — `skip_constitution_check`, `bypass_spec_artifact_gates`, `force_artifact_without_independent_test`, `bypass_stride_walk`, `bypass_adr_status_state_machine`, and the rest — so a type checker rejects any consumer that tries to call one.

## Why it is hard to replicate

The templates are the easy 10%. The hard 90% is the *discipline encoded as refusal*: each gate has to be checked *and* the rendered output has to be self-verified *and* the result has to be a typed, observable refusal (with a `gate_active=False` flag and a reasoning chain) rather than a swallowed exception, *and* the Protocol has to be designed so the bypass methods don't exist to call. Then it has to be proven with adversarial tests (a spec with no test refuses; a plan with no principle refuses; the analyzer flags a hand-broken chain). That's the part teams skip when they build it themselves — and the part that makes the difference between "we have templates" and "we cannot ship an ungated artifact."

## Where it pays off most

Any team that ships under audit, certification, or change-control pressure — regulated software, infrastructure, anything where "show me the spec, the security review, and who signed off" is a question someone will eventually ask. It is also the natural backbone for an AI coding agent: point the agent at the suite and every feature it proposes is born with a gated spec chain instead of a wall of unverifiable prose. The cost is a single stdlib-only package; the payoff is artifacts that are consistent by construction and stay that way under the analyzer.
