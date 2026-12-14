---
name: planner
description: Use for ticket grooming, scoping, breaking a big change into sub-tickets or epics, and writing PLAN.md. Big change means a new feature, a change across repositories, or a change to schemas, authentication, money, migrations, deletion, or other high-risk state.
when_to_use: "groom ticket, scope, epic, sub-tickets, break down, PLAN.md, architecture plan, decision register, MR plan, commit plan, phase 0, rollout, rollback, oracle, cleanup phase"
---

# Planner

Use the templates in [templates.md](templates.md).

## Flow

1. Run 1 grooming session. Investigate. Delegate collection per
   `rules/subagents.md`.
2. Write PLAN.md. Save it at the path the user names, else `./PLAN.md`. If the
   first MR is known, store it in the repository of that MR (for example in
   `.planning/`) so reviewers read it next to the code.
3. Show PLAN.md to the user. Wait for approval.
4. Draft the sub-tickets from the approved plan.
5. Write tickets to Linear or Jira only after the user approves them. This is a
   conclusive operation (`rules/safety.md`). Use the tracker skill.
6. Implement 1 sub-ticket per session.

## PLAN.md

Use the PLAN.md template. Follow these rules:

- Phase 0 is measure before build. Before any code, check every load-bearing
  assumption against production data or source code (volumes, sizes,
  throughput caps, invariants such as "table is insert-only", whether a rule
  loses rows). Record each result with its query or `path:line`. An assumption
  without a measurement stays an open question.
- Give each decision a stable ID (D1, D2, ...). Reference policies and
  constraints by ID. When a review changes a decision, edit it in place and
  note the change. Do not append a second version.
- A decision is `decided` or `open`. Resolve technical facts with evidence. Ask
  the user for preferences and tradeoffs.
- Every number states what it counts (population, filters) and has a
  re-checkable query or `path:line`. Re-run numbers from earlier plans.
- If a domain expert or an existing query defines correct output, record it as
  the oracle. Acceptance compares new output to the oracle column by column
  and reports matched, differing and missing counts (target: 0 differences).
- Estimate size and capacity (state size, row counts, rate limits, storage)
  before any production run. Name the step that measures the real value.
- A risky or irreversible step names a human approver and the measured numbers
  that the approval rests on.
- List all MRs across repositories in merge order. Include operational MRs
  (config switch, data move, backfill, cut-over), each at its own step. Mark a
  stacked MR with its base.
- End with a cleanup phase. Remove temporary objects (replay or backfill jobs,
  temporary topics, tables, connectors). Do staging first, then production.

## Review loop

The user, and optional independent reviewers, review PLAN.md. Answer each
review point by number, in the same order. State the change made to the plan.
Then update PLAN.md.

## Sub-tickets

Each sub-ticket is self-contained. A fresh session must implement, deploy and
verify from the ticket alone, without the parent ticket or earlier chat. Use
the sub-ticket template. Copy the needed facts into Context. Do not only link.

## MR rules

- Make every MR safe to revert on its own.
- Never bundle unrelated changes.
- Give an irreversible step (drop, delete, backfill overwrite) its own MR,
  after its consumers move.
- Order MRs expand, then migrate, then contract.

## Readability

The user must read the code easily.

- Each commit holds 1 idea.
- List files in reading order.
- Each MR description says where to start reading.
