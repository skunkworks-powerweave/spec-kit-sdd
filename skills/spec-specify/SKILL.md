---
name: spec-specify
description: Create a spec.md for a feature. Produces user stories, functional requirements, and the Independent Test contract — one falsifiable test sentence per story.
user_invocable: true
args: feature-name
---

# Spec-Specify

Create a spec.md artifact for a new feature or proposed change. The spec is the first artifact in the chain: spec → plan → tasks → implementation.

## When to invoke

- Before planning any new feature or change.
- Before proposing a new migration (each migration is an atomic spec).
- When retrofitting specs for existing features that lack them.
- Syntax: `/spec-specify <feature-name>` (feature name is a kebab-case slug).

## Workflow

### Step 1: Gather feature context

Ask the user:
1. Who are the primary users of this feature?
2. What problem does it solve? (1-2 sentences — the problem, not the solution.)
3. What does success look like? (observable behavior, not implementation.)

### Step 2: Write user stories (one per user type affected)

Format:
```
As a [persona], I can [observable capability], so that [value].
Independent Test: [single sentence — how to validate this in isolation without reading source code]
```

The Independent Test is CRITICAL — and the generator REFUSES to write a spec where any story lacks one. If you cannot write a falsifiable single-sentence test, the story is too vague. Examples:
- Good: "Call the export endpoint and assert a downloadable archive is returned."
- Bad: "The feature works correctly."

### Step 3: Write functional requirements (FR-###)

Number sequentially. Each FR must be atomic, verifiable (has a yes/no test), and free of implementation detail.

### Step 4: Declare scope boundaries

What's explicitly NOT in this spec. Prevents scope creep.

### Step 5: Generate

Call the suite's `generate_spec(tenant_id, feature_name, user_stories=..., independent_tests=...)`. It assigns the next `NNN`, renders `specs/NNN-<feature>/spec.md` with an Independent Test per story, self-verifies the header is present, and writes the file. A missing or blank Independent Test returns `state="IndependentTestGateViolation"` — fix the story and re-run.

### Output format

```markdown
# Spec NNN — [Feature Name]

## Overview
[2-3 sentences]

## User Stories
[one per persona affected, each with an Independent Test]

## Functional Requirements
[FR-001 …]

## Out of scope
[explicit list]
```
