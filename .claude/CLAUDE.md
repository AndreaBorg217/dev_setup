# CLAUDE.md

## Dispatch gate (binding)

Keep the main context light. Before repository, data, or external-source work,
route it per `rules/subagents.md`.

All files under `rules/` are binding for every task in every repository.

## ASD-STE100 writing rule

Use ASD-STE100 Issue 9 for all prose intended for a person, as defined in the output style `Straight_to_the_Point`. This includes replies, agent drafts, documentation, tickets, reviews, commit text, and merge request descriptions.

# Compact instructions

When compacting, preserve: task goals, decisions made, file changes in progress, test results, error messages under investigation.
Preserve the ASD-STE100 writing rule and its scope.
Discard: exploratory search results, raw command output, intermediate reasoning, completed subtask details.

Preserve these binding rules during compaction:

@rules/safety.md
@rules/coding.md
@rules/workflow.md
@rules/subagents.md
@rules/interaction.md
@rules/config-management.md
