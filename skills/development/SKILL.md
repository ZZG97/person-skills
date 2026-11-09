---
name: development
description: Implement, debug, refactor, and review software using root-cause fixes, clear contracts, restrained abstractions, and evidence-based verification. Use for concrete code changes, implementation decisions, and proposal or code review; excludes read-only code explanations and deployment-only operations.
---

# Development

Use the repository's instructions, architecture, verification commands, and
accepted requirements as the project-specific contract. This Skill supplies
cross-project engineering judgment and review methods, not a directory layout,
framework, or permission to deploy.

## Understand The Change

Establish the requested outcome, current behavior, relevant callers, and how the
result will be checked. Inspect actual code and existing capabilities before
choosing an implementation. Ask about an ambiguity when it would materially
change behavior or scope; continue independent investigation where useful.

Before declaring a platform incapable, inspect the complete relevant parameters,
SDK types, and protocol events. When a probe fails, check whether the probe itself
closed, cancelled, or otherwise invalidated the path.

## Fix The Right Owner

- Fix the cause in the module that owns the behavior. Prefer correcting and reusing
  an existing API over adding a replacement or making callers compensate for a
  broken contract. Keep downstream business details out of general upstream APIs.
- Optimize for sound overall architecture within the task's cost and scope, not
  merely the smallest diff. A needed interface or ownership change is legitimate;
  unrelated refactoring still needs its own reason and authorization.
- When an upstream fix is outside the authorized or practical scope, keep any
  necessary workaround explicit and localized; report its limitation instead of
  presenting it as the underlying fix.

## Keep Abstractions Useful

- DRY means one owner for the same knowledge or rule. Similar-looking assignments
  do not automatically represent duplicated knowledge. Search for an existing
  implementation before writing another one.
- Add a layer, interface, helper, or shared component when it clarifies ownership,
  removes repeated decisions, or serves a concrete extension need. Weigh the
  maintenance cost of indirection and fragmented control flow.
- A single-use function can be useful when its name explains a substantial step.
  Reuse count and line count alone are not extraction rules. Avoid speculative
  frameworks and generators when existing tooling or direct code meets the need.

## Make Contracts And Failures Explicit

Prefer types, schemas, and compile-time checks for guarantees they can establish.
Validate external input at its boundary; keep raw untyped payloads out of internal
logic. A cast or non-null assertion is not evidence that a runtime condition holds.

Represent expected failures in the API's result, error contract, or documented
exceptions. For unexpected invariant violations, stop the affected operation and
preserve useful diagnostics rather than silently substituting defaults or success.
Choose the smallest failure boundary that can preserve correctness: an isolated
task can fail independently, while corrupted shared state may require stopping the
process. Do not assume either recovery or whole-process termination is always safe.

Catch errors for real recovery, cleanup, or added diagnostic context while retaining
the failed outcome. Retry only when the failure and repeatable effects justify it;
an uncertain external effect must not be blindly replayed.

Be willing to make breaking changes to fix a wrong interface or design. Update
affected current callers, implementations, tests, and documentation together instead
of contorting the solution around the old API. Do not add legacy entrypoints, dual
paths, transition adapters, or fallback behavior by default. Preserve compatibility
only when the user or the project's accepted contract explicitly requires it; do
not invent that requirement from hypothetical callers.

## Implement And Verify

Keep investigation, design, implementation, and testing with one implementing
conversation rather than a fixed chain of roles. If new evidence changes the
agreed goal, explicit requirements, or a major risk tradeoff, surface that decision
before continuing dependent work. Refactoring an incorrect internal interface
within the agreed task is an implementation choice, not a new approval gate.

Use targeted tests or experiments for changed behavior, relevant failure paths,
and explicit project requirements. For a bounded low-risk wording change, inspect
the real diff without inventing tests. Follow required repository checks; broaden
testing when changes or unresolved evidence justify it, not to inflate test counts.
Tests should use isolated data and controlled dependencies. Live external effects
or deployment require the applicable authorization, not just a desire to verify.

When debugging, reproduce and inspect the failing path, logs, stack, or debugger
evidence. After a speculative fix fails, gather more evidence before trying another
guess. An intermittent failure remains evidence of a problem; a fixed count of
successful reruns does not establish that its cause disappeared.

## Select Review By Risk

- Read-only investigation needs no code-review ceremony. For low-risk wording or
  similarly bounded edits, briefly inspect the actual diff and affected behavior.
- Ordinary feature work needs an independent review of the completed code before
  calling it ready. A small diff can still change instructions, authority, or effects.
- Important boundaries, including session models, durable data, permissions, and
  deployment, need an independent proposal review before coding as well as a final
  code review. Investigation needed to prepare the proposal may proceed first.

When reviewing or arranging either review, read [the review method](references/review.md)
and the repository's review guidance. Independence means a fresh context using an
available reviewer or subagent, not a different or more costly model. Keep one
maintained review method; do not recreate it in project handoffs.

## Deliver The Result

Inspect the final diff, preserve unrelated work, and update documentation made
stale by the change. Report the resulting behavior, verification, and material
remaining gaps. Separate source-level checks, instance activation, and real user-flow
acceptance; do not imply one from another. Identify any user decision or separately
authorized operational step still needed.
