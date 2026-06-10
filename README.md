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

<!-- POWERWEAVE-SEO:START -->

---

## About Powerweave Skunkworks

**Powerweave Skunkworks** is the **AI R&D division** of [Powerweave Software Services](https://powerweave.com) — a rapid-innovation lab that turns real-world product feedback into working, reusable, open-source building blocks. Working in parallel to the main engineering backlog, a lean, cross-functional team of product and technology specialists (UX, data, software engineering, and AI) fast-tracks high-priority ideas into validated modules ready for full-scale build-out.

**`spec-kit-sdd`** is one such building block — a **de-domained, MIT-licensed, dependency-light** component extracted from Powerweave's internal R&D and engineered to be forked into any SaaS or enterprise product.

- 🧪 **Powerweave Skunkworks on GitHub** — the organization hosting this repository
- 🌐 **Powerweave** — https://powerweave.com
- 💼 **Powerweave on LinkedIn** — https://www.linkedin.com/company/powerweave

## About Powerweave

[Powerweave Software Services Pvt. Ltd.](https://powerweave.com) is a digital-transformation company founded in 2001 and headquartered in Mumbai, India. With **25+ years of experience**, **1,700+ professionals**, and **350+ global customers**, Powerweave builds platforms, processes, and teams across **enterprise eCommerce, AI-powered procurement, Microsoft Dynamics ERP, business services, and sustainability** — with a strong focus on **cutting-edge AI automation** that streamlines workflows, reduces manual errors, and accelerates decision-making. Powerweave is **ISO 27001:2013** certified.

**Explore Powerweave**
- 🌐 Website — https://powerweave.com
- 💼 LinkedIn — https://www.linkedin.com/company/powerweave
- 𝕏 Twitter / X — https://twitter.com/powerweave
- ▶️ YouTube — https://www.youtube.com/channel/UCE1t_rg38z4n5BAg29PDZFA
- 📘 Facebook — https://www.facebook.com/PowerweaveSoftwareSolutions/
- 🛒 Enterprise eCommerce — https://www.powerweave.com/solutions/enterprise-ecommerce/
- 📦 AI-Powered Procurement — https://www.powerweave.com/solutions/procurement/
- 🧮 Microsoft Dynamics ERP — https://www.powerweave.com/solutions/microsoft-dynamics-erp/
- 🌱 Snowkap — Sustainability — https://www.snowkap.com/
- 🎨 Powerweave Studio — https://www.powerweavestudio.com/
- 🧑‍💼 About Us & Leadership — https://www.powerweave.com/about-us/
- 🚀 Careers — https://www.powerweave.com/careers/

## Maintainers — Powerweave Skunkworks

- [Rajesh Patel](https://www.linkedin.com/in/rajesh-patel-7ba1164/)
- [Tarun Bhasin](https://www.linkedin.com/in/tarun-bhasin/)
- [Ayadi Mishra](https://www.linkedin.com/in/ayadimishra-climate-adaptation-and-ecosystem-restoration/)
- [Rahil Naik](https://www.linkedin.com/in/rahil-naik-b32244349/)

---
<sub><b>Keywords:</b> spec-driven-development · sdd · spec-kit · adr · threat-model · governance · documentation · guardrails · Powerweave · Powerweave Skunkworks · AI R&D · open source · MIT · Python · forkable.</sub>

<!-- POWERWEAVE-SEO:END -->
