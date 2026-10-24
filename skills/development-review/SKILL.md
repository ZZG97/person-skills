---
name: development-review
description: Review development proposals before changes to important boundaries, and independently review completed feature changes using requirements, actual code, commit ranges and verification evidence. Use when coordinating or performing design review or code review; ordinary low-risk wording edits need only a brief check.
---

# Development Review

Choose review depth by the behavior affected. Keep investigation, design,
implementation and testing with one implementing conversation. Do not require a
permanent architect or a fixed planning/development/testing role chain.

## Select The Review

- Low-risk wording or similarly bounded changes: check the actual diff and affected
  behavior briefly. Do not require a separate reviewer merely to satisfy a ritual.
  Small diffs that change instructions, access or side effects can still be material.
- Ordinary feature work: independently review the completed code before calling it
  ready. Tests alone, regardless of count, do not constitute review.
- Important boundaries (conversation/session model, durable data structures,
  permissions, deployment or comparable risk): independently review a short
  proposal and current code **before coding**, then review the completed change.
  Investigation needed to write the proposal may proceed first.

Independence means a fresh context, not a different model. Use an available fresh
subagent or review conversation, without inheriting the developer's full transcript.
Use the existing work model configuration unless the user requests otherwise;
do not silently select a costly model. The coordinator supplies a bounded handoff,
so the user does not carry messages between roles. Keep one work topic per matter;
an independent subagent need not create another matter. In Sage, a work topic
cannot create other work topics: use an available fresh subagent there, or return
the review handoff to the main coordinator to arrange it through existing tools.
Never label a developer's self-check as independent review. If no independent
execution path is available, report that specific gap after checking the actual
interfaces; do not build a review platform to fill it.

Read repository instructions and `REVIEW.md` if present. They own project-specific
invariants and verification commands; this Skill owns the review method. Review
does not create deployment, messaging or other execution authorization.

## Before Coding: Challenge The Proposal

Provide the original request, agreed constraints/tradeoffs, repository location
and baseline commit, relevant code entry points, and a short proposal answering:

- What user outcome and acceptance criteria are required?
- What will change, where, and why does that owner fit?
- What simpler option or existing capability could meet the goal?
- How will existing behavior, stored data and external effects be affected?

The reviewer reads the actual implementation and relevant contracts, not just the
proposal. Check whether the need is established, whether existing capabilities can
be reused, whether the design is too heavy, and which failure/compatibility or
authorization boundaries matter. Before declaring a platform incapable, inspect
the complete relevant interface parameters, SDK types and protocol events; rule
out a faulty probe when an experiment fails.

Return one of: reasonable to implement; concrete revisions needed; or missing
evidence/decision. Explain decisive reasons and the simplest viable alternative.
Do not turn implementation preferences into new product requirements. The
implementer may provide counterevidence; material disagreements return to the
coordinator, with goal changes or major risk tradeoffs for the user.

## After Implementation: Review The Change

The handoff contains:

- Original requirement and acceptance criteria, agreed tradeoffs and exclusions.
- Repository/worktree, explicit base and head commit IDs, and any uncommitted
  changes separately identified. Do not review a moving `HEAD` as if it were fixed.
- Actual diff and relevant surrounding code, callers, contracts and tests. Give
  access to the repository; a developer's summary cannot substitute for these.
- Verification performed, results and evidence paths, plus known gaps. Separate
  source checks, instance loading and real user-flow acceptance.

Confirm the range and inspect `git diff <base> <head>` and relevant code yourself.
First review covers the complete change within that scope: requirement fit,
correctness, regressions, failure/recovery paths and applicable project invariants.
Trace concrete scenarios across boundaries; run focused checks when they resolve
uncertainty. Existing tests passing is evidence, not proof of all behavior. Do not
execute live external effects just to review code.

Report findings in order of user impact. Each actionable finding states:

- Trigger/preconditions and the resulting user impact.
- File/line and code evidence connecting cause to outcome.
- What verification missed it, or what evidence remains missing.

Separate demonstrated defects from plausible risks requiring evidence and optional
style suggestions. Keep unrelated old defects outside the blocking scope unless
this change makes them materially worse. No finding quota: an explicit no-findings
result is valid. State the reviewed base/head, coverage, checks and remaining gaps
even when no actionable issue was found; do not equate that with production loaded.

## Resolve And Converge

The implementer checks findings against first-hand code or experiments. Fix valid
issues; explain counterevidence or an accepted tradeoff for disputed ones. Do not
mechanically edit code to satisfy the reviewer or invent changes to appear useful.

Default to one complete review and one focused re-review after corrections. The
second pass verifies each finding's disposition and the new diff, broadening only
where those changes create new risk. Record its exact head and any unresolved
material issue. A material commit after the reviewed head needs supplementary
review; do not extend the approval silently.

If a third pass is needed, stop automatic reviewer/developer back-and-forth and
return the remaining issue, evidence and options to the main coordinator. They
decide whether a bounded fix remains or the design needs reconsideration. Two
passes are a convergence checkpoint, never permission to ship known substantive
defects. Resolve them or record an explicit authorized tradeoff; pure style and
unrelated old issues must not block indefinitely.

The main coordinator reviews the final outcome and checks decisive evidence as
needed, without repeating the whole repository review. Continue safe, reversible
corrections within existing authorization. Ask the user only for choices affecting
their goal or major risk, or actions requiring new authorization; AI approval
neither replaces nor adds a mandatory human approval gate.
