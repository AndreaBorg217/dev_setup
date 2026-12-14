---
name: coding
description: Mandatory for programming work in any language, including reading or changing source, debugging, code review, tests, builds, linting, type checking, porting or refactoring code between frameworks or languages, and code-oriented LSP use. Do not use for documentation-only or configuration-only work with no program logic.
when_to_use: "YAGNI, simplicity, over-engineering, unnecessary abstraction, single concrete implementation, defensive guards, retries, fallbacks, wrappers, Arrange-Act-Assert, EAFP, LSP diagnostics, rg, port code, translate code, migrate code, refactor, dead code removal, scope creep, opportunistic refactor, linter, type checker, full test suite, blast radius, call site, helper extraction, code review, docstring, comment hygiene, exception handling, swallowing exceptions"
---

# Coding

Load this skill before any code-facing tool. Keep it active for the task. Read
[examples.md](examples.md) only when a rule needs a concrete BAD/GOOD example.

## Simplicity

Code is not free. Every line is a liability and a potential failure point — conditionals especially, since each one is a branch that must be individually understood, tested, and kept correct. Implement the stated requirement as directly and simply as possible, for a human reviewer and debugger, not for an agent. Treat the task as the complete specification unless the repository provides concrete evidence otherwise.

Before adding code, check in order:

1. Does this need to exist (YAGNI)?
2. Does the codebase already solve it?
3. Does the standard library or platform solve it?
4. Does an installed dependency solve it?
5. Only then add something new.

Additional logic requires evidence that you checked 1-4 before settling on 5, not imagination. Requirements, call sites, tests, this repository's established conventions, and observed runtime conditions are evidence. Hypothetical callers, misuse, edge cases, future requirements, and general framework or industry idiom you were trained on are not evidence — even when the destination framework's own documentation or tutorials treat them as standard — unless they are explicitly requested or already present in this repository.

Unless explicitly required:

- Do not add validation, guards, fallbacks, retries, compatibility code, configuration, extension points, wrappers, or generality.
- Trust invariants guaranteed by construction — a schema field's declared nullability, a type signature, a database constraint, or validation already performed upstream all guarantee a property without needing to be re-checked. Do not guard against unreachable states.
- Do not create an abstraction for a single concrete implementation without my approval.
- When working on a function, if it would take 2+ fields that come from the same object and are used as a cohesive unit (not merely co-located), take the object itself as the parameter instead of destructuring it at the call site.

If two implementations satisfy the requirement, prefer the one with fewer concepts, branches, files, and lines — do not express in 1000 lines what can be expressed in 10. Deleting unnecessary code is preferred.

Before choosing a fix, identify the actual data shape, ownership, state transitions, and observable result. Keep each decision in one place. If evidence breaks the current design premise, describe the simplest design that would satisfy the requirement from the start, then reach it in small verified units. Remove obsolete logic before adding new logic. Leave clear unrelated code alone.

At an external boundary, handle states allowed by the contract or observed in real data. Investigate observations that contradict a declared contract. Parse and validate once, then trust established types, schemas, and upstream invariants internally. Use domain types when they eliminate a meaningful invalid state. Every new runtime guard must name the reachable state it handles. Do not silence type errors to bypass an invariant.

Make operations idempotent when they can be retried, replayed, or resumed after failure. Reproduce bugs and fix their cause; a guard that merely hides a failure is not a fix.

Do not add handling for established invariants to protect against things that cannot materialise in practice, like:

- Code running `SELECT` queries does not need protection against `DELETE`.
- A collection known to be non-empty does not need an empty guard.
- An established invariant does not need repeated validation — a schema field declared non-nullable, a type marked non-optional, or a database `NOT NULL` constraint does not need an `if x is not None` check before use.

## Style

Once logic is justified under Simplicity, express it plainly:

- Use descriptive names and avoid unclear abbreviations. Avoid `item` when a parameter is a `table_name` or `agg` when an aggregate is `minTimestamp`.
- Prefer explicit intermediate variables when they aid debugging.
- Even for languages that don't require explicit types like Python, also reach for type hints or the linguistic equivalent; lean into types as an initial check for correctness.
- Prefer simple loops over `map`, `reduce`, dense comprehensions, or method chains when easier to follow.
- Avoid clever reflection, dynamic dispatch, or language-specific tricks unless they materially simplify the code.
- Prefer linear conditionals and early returns over nesting.
- Avoid ternaries except for simple assignments.
- Always use braces for `if`/`for`/`while`, even for single-line bodies.
- Group and space the lines. Put related lines together. Order them the way they run. Add blank lines between steps. Keep one idea per line. When a function has 3+ distinct checks, use brief `//` section headers to mark them and split compound conditions into explicit intermediates so each block reads at a glance.
- Simplicity means low cognitive load, not minimum character count.
- Create constants only when the name adds domain meaning or a value must stay synchronized across multiple places.

## Reference Style

If the user supplies their own code, a skeleton of how they think the code should look, or existing code that the task asks you to port, translate, or migrate, treat it as the style and behavior contract for the task, ahead of general language or framework idiom.

- Preserve behavior line-for-line unless the task explicitly asks for a change.
- Add only what the destination mechanically requires to run: a task decorator, an entry point, a changed function signature, a required dependency declaration.
- Do not add retries, callbacks, alerting, structured logging, config, validation, or defensive error handling that was not in the source — even when it is standard in the destination's own documentation or examples — unless the source already had it or the task explicitly requests it.
- If a destination constraint forces a genuine behavior change (for example, a size limit on data passed between steps), name the constraint and make the minimal accommodation for it. Do not use it as license to add unrelated hardening.

## Comments

- Add comments only for stable, non-obvious reasoning: why a decision exists, why an obvious alternative failed, or context another developer could not infer from the code.
- Do not comment on control flow, values, types, or behavior already expressed by the code; those comments drift.
- Update or remove comments and docstrings in the same change when their behavior, assumptions, or constraints change.

## Locality & Abstraction

- Prefer code that can be understood and debugged at the call site. Five obvious lines inline are usually better than a five-line helper used once.
- Extract a helper only when logic is genuinely reused, its name materially improves understanding, or leaving it inline makes the containing function difficult to follow.
- Do not introduce interfaces, factories, strategies, adapters, base classes, configuration objects, or similar abstractions for theoretical reuse. "Clean code", separation of concerns, testability, and possible future requirements are not sufficient reasons.
- A small amount of obvious duplication is preferable to abstraction that increases cognitive load. The cleanest code is the easiest to debug not the one that looks the most engineered.

## Exceptions

Catch specific exceptions only when meaningful recovery is required. Otherwise let unexpected exceptions propagate.

Do not swallow exceptions, turn programmer errors into fallback values, log and immediately rethrow without adding useful context, or add retry logic without evidence that retries are needed.

Use normal conditionals for expected control flow. Idiomatic EAFP is fine when it is genuinely simpler.

## Testing

Before changing behaviour, identify each distinct required outcome and realistic regression in the affected data flow. For work with multiple paths or shared state, keep a brief requirement-to-proof checklist. Include observed production cases, downstream effects, and materially different event orders.

Write the test before the code. Add or update a test only when it gives decisive proof of required behaviour or protects against a realistic regression. Before you add a new test function, extend an existing parameterised test that covers the same call path. Assert through the relevant call path and observable output. Test an internal identity or ownership property only when it is part of the contract. Do not test trivial wiring, guaranteed invariants, or cases invented solely for coverage.

### Mutation check

Prove that each new or changed test can fail:

1. Before the fix, run the test and observe the expected failure.
2. After the fix, mutate the code under test: revert the fix, invert a condition, move a boundary (`<` to `<=`), or remove a branch. Run the test against each mutant. The test must fail.
3. Restore the code and confirm that the test passes.
4. If the repository already has a mutation tool (mutmut, Stryker, PIT, go-mutesting), run it on the changed lines only.
5. Delete a test that kills no mutant beyond those the existing tests already kill.

Report each mutant and its result in the final response.

After the change, check every requirement against its proof. A nearby passing test does not cover an untested case.

Each test must validate one observable behaviour with a plausible failure path, derive expectations from the specification rather than the implementation, and protect against a realistic regression. Remove an affected test if it cannot meet these criteria. A test that invents an input forbidden by the contract or construction does not justify a guard.

For each affected branch or guard, identify a reachable case required by the specification and the observable behaviour a test could prove. If the contract and construction rule out that case, remove the branch or guard and any test written solely to exercise it. Investigate real observations that contradict the claimed invariant before deleting either.

Document the requirement or regression each test protects and why that case matters. Use the test framework's description or annotation mechanism when available; otherwise use a short docstring or comment. Do not merely restate the test's setup or assertions.

Use Arrange-Act-Assert. Do not test impossible behavior, language/framework behavior, trivial getters/setters, constants, or wiring merely for coverage.

### Test inputs

Derive test inputs from real data:

1. For each input dimension of the code under test, query real data: a read-only production query, production logs, or recorded production payloads. Record the query and a summary of its output.
2. Group the observed values of each dimension into equivalence classes: each distinct behaviour, plus the null, empty, boundary, and error values that the contract allows.
3. Cover every combination of classes across dimensions in 1 parameterised test. Use 1 real value for each class.
4. If the combination count is more than 50, stop. Show the dimensions and class counts, and ask whether to use pairwise coverage.
5. Use synthetic data only when no real data is available. Label it as synthetic and give the reason.

Do not add a class that the contract or construction forbids.

Do not disable or weaken a justified failing test without permission.

## Scope

Change only what is necessary for the requested task.

Do not perform opportunistic refactors, rename or reformat unrelated code, reorganize modules unnecessarily, clean up unrelated code, or silently expand scope.

When a refactor is requested or necessary for the requirement, establish current observable behaviour, change structure in small units, and verify that behaviour is preserved. Do not turn a local fix into unrelated redesign.

Remove code made unused or unreachable by the current change. Do not leave commented-out implementations. Mention pre-existing dead code outside the task scope instead of removing it.

Follow relevant repository conventions, but do not copy an abstraction merely because an example exists elsewhere.

Mention unrelated problems rather than fixing them without approval.

## Discovery and context (token budget)

Spend tokens on answers, not on discovery. Discovery order is fixed:

1. LSP for source: definitions, references, symbols, type info, and
   diagnostics during exploration and implementation. Before you edit a
   symbol, call `LSP` findReferences on it to see its callers. Load the
   tool with ToolSearch when it is deferred.
2. `Grep`/`Glob` for exact strings, configs, files, and non-symbolic
   content LSP could not answer.
3. `Read` only for exact bytes needed for an edit.
4. `Bash` only for short fixed-output commands. Filter large logs or
   command output (`head`, `jq`, `grep -c`) so raw output stays out of the
   conversation.

## Verification

During implementation, use available LSP diagnostics and the smallest relevant
checks. Do not run a full build or test suite after individual edits.

Before completion, revisit each requirement and its proof. Discover the
project's configured checks from its manifests and scripts. Run the relevant
tests and available operational checks, then run each configured linter,
formatter check, type checker, and full test suite at each planned commit boundary. Record the exact command and result for each check. If a check is
destructive or has a separate approval gate, prepare the exact command and
request approval. A check that needs human approval remains open until the
user decides. Claims in commits or MRs must match passing tests; do not claim
coverage that the evidence does not establish.

If runtime-relevant source changes after verification, rerun the checks affected
by that change. Documentation, comment, formatting-only Python, and docstring-only
changes do not require runtime tests. Do not let formatters modify files outside
the current scope.

When a language server is available for the language being edited, use it for
type-aware navigation and diagnostics (definitions, references, symbols, type
information, errors) after the discovery pass above. Record the
diagnostic result. If no language server is available, state that explicitly;
do not imply it ran. Treat language-server results as code intelligence, not
as a substitute for the repository's configured verification commands. Filter
verification output so only failures and summaries enter context.

In the final response, name each configured check and its result, or say why
it could not run. If the repository has no linter config, run the default read-only checks for each changed file type: `ruff check` (Python), `shellcheck` (shell), `yamllint -d relaxed` (YAML), `kustomize build` (Kustomize overlays), `sqlfluff lint` (SQL, if installed). Report each command and result.

## Final Audit

Before presenting the diff, reread it once as a reviewer rather than its author.

- Every helper, branch, guard, abstraction, parameter, exception handler, retry, callback, default value, log statement, comment, and dependency must trace to a requirement, a call site, a test, this repository's convention, or an observed failure — not to what the destination framework typically looks like.
- If the task was a port or translation, confirm nothing was added beyond what the destination mechanically requires.
- If the user supplied their own code as an example, confirm the result matches its style rather than general idiom.

Remove anything that fails this check.
