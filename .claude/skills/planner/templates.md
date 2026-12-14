# Planner templates

## PLAN.md

```markdown
# <Title>

## Why
Problem and measured impact. Give each number with its query or `path:line`.

## What
- Outcome:
- Scope:
- Out of scope:

## Decisions
D1. <Decision>
- Why:
- Alternatives and tradeoffs:
- Evidence:
- Status: decided | open

## Open questions
Q1. <Question> (owner: <name>)

## Phase 0: measurements
For each load-bearing assumption: the assumption, the query or `path:line`,
the result, and the date. An assumption without a result is an open question.

## Phases and sub-tickets
Order, dependencies, and which sub-tickets can run in parallel.

## MR list
All MRs across repositories in merge order, including operational MRs
(config switch, data move, backfill, cut-over). Mark each stacked MR with its base.

## Size and capacity
Estimates (state size, row counts, rate limits, storage) and the step that
measures the real value before a production run.

## Rollout and rollback
Overall plan. Name a human approver for each risky or irreversible step and
the measured numbers the approval rests on.

## Cleanup phase
Remove temporary objects (replay or backfill jobs, temporary topics, tables,
connectors). Staging first, then production.

## Acceptance
Checkable criteria. If an oracle exists, name it as the reference and compare
the new output to it column by column. Report matched, differing and missing
counts (target: 0 differences).

## References
URLs.

## Evidence log
Dated, re-checkable commands or queries with their output.
```

## Sub-ticket

A fresh session must implement, deploy and verify from the ticket alone.

```markdown
# <Title>

## Goal

## Context
Copy the needed facts. Do not only link.

## Ships
Exact files and edit sites as `path:line`. Name the precedent file to copy.

## MR plan
Ordered MRs per repository. For each MR: what it changes, and why it is in
this position (for example: stop reading before stop writing; expand before
contract). Say where to start reading.

## Commit plan
Per MR, numbered commits. Each commit: 1 behaviour with its tests, files
listed in reading order.

## Deploy
Exact steps and what applies the change: CI, Argo CD auto-sync, or a manual command.

## Verify
Per MR: commands or queries with the expected result.

## Rollback
Per MR: what a revert does, and any data or DDL caveat.

## Depends on / Blocked by

## Done when
```
