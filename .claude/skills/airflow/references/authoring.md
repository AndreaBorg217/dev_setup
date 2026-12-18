# Airflow authoring rules

Full runnable code for every pattern below lives in
[examples.md](../examples.md); operational and debugging commands live in
[reference.md](../reference.md).

# Authoring principles

- A task should be a small idempotent piece of work that can be retried without side effects. Before looping over a list inside a task, consider `.expand()` instead - see "Serializing mapped instances" below for the case where instances must run strictly one after another.
- Follow "Naming" for every task, parameter and variable.
- Always consider side effects of a retry -> alerts, writes to a sink, etc.
- Cap parallelism with Airflow limits, not code. See "Concurrency" for each limit and "Serializing mapped instances" for the `1`-instance case.
- Every mapped task sets `map_index_template`, so each instance shows its input instead of `0`, `1`, `2`. In a `@task`, reference the expanded argument by name: `@task(map_index_template="{{ table_name }}")`, a key of it: `"{{ shop['name'] }}"`, or several arguments: `"{{ shop }} {{ month }} {{ batch }}"`. Never use `task.parameters`: it does not exist on TaskFlow operators in Airflow 3, and every mapped instance fails with `UndefinedError`.
- Use `get_current_context()` inside the task body instead of passing context variables (e.g. `logical_date`) as a parameter. Do not use `**context` or an injected `ti=None` parameter in a TaskFlow task. A task should only receive XComs it cannot compute itself, and only the ones it needs. This by definition excludes context variables and Airflow variables defined as `AIRFLOW_VAR_*` or through UI.
- Prefer TaskFlow decorators (`@task`, `@task.sensor`, `@task.branch`, `@task.short_circuit`, `@task_group`) for custom Python logic; use purpose-built operators/sensors when one already implements the required external-system behavior (e.g. `TriggerDagRunOperator`) rather than reimplementing it as a `@task`. Define the DAG with `with DAG(...)` syntax.
- Default the `schedule` parameter to `CronTriggerTimetable`.
- Set `max_active_runs=1` explicitly on every DAG. Do not rely on the Airflow default (`max_active_runs_per_dag`, 16). A value above `1` requires a code comment on the same line that states why concurrent runs are safe, for example `max_active_runs=3,  # runs write disjoint date partitions; no shared state`.
- Use `pendulum` throughout for all date/time handling (`pendulum.datetime(...)`, `pendulum.duration(...)`, `pendulum.now("UTC")`, `.to_datetime_string()`) rather than the stdlib `datetime`/`timedelta`.
- Type-hint every task's parameters and return value using the stdlib `typing` module.
- Unless code is repeated, prefer inline logic inside the task definition over extracting a function - see "Serializing mapped instances" for the one exception.

# Naming

A reader must know what a task does, and to which object, from its `task_id` alone - in the graph view, in logs and in alerts.

Tasks:

- Name a task `<verb>_<object>` in snake_case: `create_staging_table`, `load_orders`, `send_failure_report`. The object names the real thing the task acts on.
- Do not use a verb without a specific object, or a vague verb: `prepare`, `process`, `handle`, `run`, `execute`, `do_work`, `step_1`, `task_a`, `main`. If the only name you can find is vague, the task does too many things - split it.
- Keep the function name and the `task_id` the same. Do not set `task_id=` to a different name on a `@task`.
- Use a fixed verb for each kind of task:

| Kind | Pattern | Example |
|---|---|---|
| Read state, no change | `get_`, `list_`, `check_` | `list_tables`, `check_cluster_exists` |
| Create or change state | `create_`, `load_`, `update_`, `delete_`, `drop_` | `load_orders`, `drop_staging_table` |
| Sensor | `wait_for_<resource>_<state>` | `wait_for_cluster_available` |
| `@task.branch` | `choose_<decision>` | `choose_load_mode` |
| `@task.short_circuit` | `has_<condition>` or `is_<condition>` (a question that returns `bool`) | `has_new_orders` |
| Teardown | `delete_` or `drop_` + the setup's object | `drop_staging_table` |
| Notification | `send_<message>` | `send_failure_report` |

- Name a `@task_group` for the unit it produces: `orders_load`, `staging_table_lifecycle`. Do not repeat the group name in its child task ids - Airflow already prefixes them.

Parameters and variables:

- Name a value for the domain thing it holds, not its type or origin: `table_name: str`, `orders: List[Dict]`, `cluster_id: str`. Do not use `data`, `result`, `res`, `output`, `info`, `spec`, `config`, `obj`, `item`, `x`, `tmp`.
- Use a plural name for a list and the singular for one element: `.expand(table_name=table_names)`.
- Include the unit in a name that holds a quantity: `timeout_seconds`, `max_size_bytes`, `row_count`.
- Name a `bool` as a question: `is_manual_run`, `has_new_rows`.
- In the DAG body, name the `XComArg` a task returns for the value it holds, not for the task: `table_names = list_tables()`, not `t1 = list_tables()` or `list_tables_task = list_tables()`.
- Name module constants in SCREAMING_SNAKE_CASE (see "Params, config, and constants").

```python
table_names = list_tables()
staging_tables = create_staging_table.expand(table_name=table_names)
load_staging_table.expand(staging_table_name=staging_tables) >> send_load_report()
```

# Concurrency

Banned inside DAG and task code: `threading`, `concurrent.futures` (`ThreadPoolExecutor`, `ProcessPoolExecutor`), `multiprocessing`, `asyncio.gather` fan-out, and any other in-task worker pool. Hidden parallelism bypasses the scheduler, pools, retries, and per-item visibility in the UI.

Get parallelism from Airflow instead: split the work into task instances (`.expand()`, separate tasks) and bound it with Airflow's own limits:

- `max_active_tis_per_dag` on a task - caps concurrent instances of that task across all active runs.
- `max_active_tasks` on the DAG - caps concurrent task instances within one DAG run.
- `max_active_runs` on the DAG - caps concurrent DAG runs.
- `pool` / `pool_slots` - caps load on a shared external system across DAGs.

Write the reason for each limit in a comment on the same line. A reader cannot tell a memory limit from a guess. Memory per pod and one open connection per instance are typical reasons.

```python
with DAG(dag_id="copy_tables", max_active_runs=1, max_active_tasks=4, ...):

    @task
    def list_tables() -> List[str]: ...

    @task(max_active_tis_per_dag=2)  # each copy holds 1 source connection
    def copy_table(table_name: str) -> None: ...

    copy_table.expand(table_name=list_tables())
```

# Retries and backoff

- Task-level: `retries`, `retry_delay` (base `timedelta`), `retry_exponential_backoff` (bool), `max_retry_delay` (cap). Set sane defaults in `default_args`, override per-task only where needed - see "Serializing mapped instances" for the `retries=0` case.
- With `retry_exponential_backoff=True`, wait grows roughly exponentially off `retry_delay`, deterministic jitter is added, and the result is capped at `max_retry_delay`. The exact arithmetic has changed across Airflow versions - check `next_retry_datetime` in the installed Airflow's `taskinstance.py` if the precise formula matters, rather than trusting a hardcoded formula.
- Banned inside a task body: hand-coded waiting and backoff - `time.sleep` loops, `while not ready` polling, `tenacity`/`backoff`/`retrying` decorators, or custom exponential-delay maths. Use these operator-level knobs for transient failures, and a sensor for "wait until X is ready" (see "Sensors"). Retry and wait behaviour then stays visible in the UI and frees the worker slot.
- One exception: a serialized mapped task (see "Serializing mapped instances"). Its steps are helper functions inside one task instance, so no sensor can sit between them. Only there, a helper may poll an external operation until it finishes. The poll loop must:
    1. Have a hard deadline from a named constant, and raise `AirflowException` when the deadline passes.
    2. Use a fixed interval from a named constant. No exponential backoff.
    3. Log each poll result.
    4. Stay inside the task's `execution_timeout`.
  Transient failures still use the task-level `retries`, not a retry loop in the helper.

# Serializing mapped instances

`max_active_tis_per_dag=1` on a mapped (`.expand()`-ed) task allows only one instance of that task to run at a time. The task holds that slot for its full runtime, so another mapped instance cannot overlap it.

An expanded `@task_group` has no equivalent throttle that serializes a whole group instance. For a mapped chain `a >> b >> c`, the dependencies enforce `a[i] -> b[i] -> c[i]` within each instance, but do not add a cross-instance dependency from `c[0]` to `a[1]`. Airflow may therefore start `a[1]` before `c[0]` finishes. Putting `max_active_tis_per_dag=1` on each child only serializes copies of that child; it does not serialize the chain as one unit.

When an expanded chain must run one logical instance at a time - `a[1]` cannot begin until `c[0]` has finished - implement the steps as ordinary helper functions called sequentially by one mapped `@task`, and set `max_active_tis_per_dag=1` on that outer task. Its task instance spans the entire chain, so the throttle serializes the logical instances rather than each step independently. This deliberately trades per-step Airflow visibility and retry control for chain-level serialization. Choose retry behavior based on whether the combined workflow is safe to rerun; the example uses `retries=0` to avoid blindly retrying a partially completed lifecycle.

Typical case: for each item in a list, `create_staging_table -> load_staging_table -> validate_staging_table -> drop_staging_table`, and the next item must not start until the previous item has dropped its staging table. An expanded `@task_group` cannot give this, so one mapped task calls the 4 helpers in sequence. The helpers may wait for external operations only under the bounded poll rules in "Retries and backoff".

Use this workaround only for that cross-instance serialization constraint. For every other use case, keep the steps as Airflow tasks and use native dependencies, TaskGroups, pools and concurrency controls, retries, and setup/teardown as appropriate.

See [examples.md#serializing-mapped-instances](../examples.md#serializing-mapped-instances) for the pattern.

# Branching and gating

The two constructs have different jobs, and mixing them up (or wiring a `trigger_rule` around the seam) is where a DAG stops reading top-to-bottom as it runs.

- **`@task.short_circuit()` means "halt the DAG here, full stop."** Leave `ignore_downstream_trigger_rules` at its default (`True`) always. If it returns `False`, everything downstream is skipped, unconditionally. Don't set `ignore_downstream_trigger_rules=False`, and don't put a `trigger_rule="none_failed_min_one_success"` join downstream of a short-circuit. Reserve short-circuit for genuine abort conditions: no new data to process, a required precondition entirely absent, a param that says "don't run today."
- **If the DAG should keep running but through one path rather than another, that's `@task.branch`'s job, not a short-circuit's.** A branch task returns the specific downstream `task_id`(s) to run next, so the decision and its consequence are both visible in the return value.
- **Fan-in after a branch is the one place `trigger_rule="none_failed_min_one_success"` is the standard, expected pattern, not something to avoid.** `@task.branch` marks every unchosen path's tasks as skipped - that's how branching works - so a join task those paths funnel back into needs this trigger*rule, or the default `all_success` would leave it permanently skipped. This differs from the short-circuit anti-pattern above: there, the trigger_rule was making a task survive a \_halt-the-DAG* decision it was never meant to survive; here, it's acknowledging the normal outcome of "exactly one of these paths runs."
- If the join needs to combine what different branches actually produced (not just synchronize), pull the branch-specific XComs by `task_ids` inside the join task's body (see "XCom" below) rather than routing a value through every branch unconditionally.
- Use `Label("condition text")` on a `>>` dependency to document why a path is taken/skipped.

See [examples.md#branching-and-gating](../examples.md#branching-and-gating).

# Fail-fast validation

- Raise `AirflowFailException` with a descriptive f-string for a check where a retry cannot help: invalid params, an unexpected status, too many mapped items, a "this should never happen" precondition. Do not use it for expected, recoverable business cases. It fails the task without using its `retries`, so never raise it for a transient failure (a 5xx, throttling, a "please try again" error).
- Raise `AirflowException`, or let any plain exception propagate, for a transient failure the task should retry, including one an API reports inside a successful response (e.g. per-item errors in a batch call). It uses the `retries` and backoff from `default_args`, so the task must be safe to rerun.
- Raise `AirflowSkipException` when a task genuinely has nothing to do (empty input list, no new data) and that's a normal, expected outcome. Prefer this over branching around the task when the "nothing to do" check only applies to one task.
- Idempotent-resource-creation pattern, for any task that provisions something external: read current state first; if it already exists in a "this task already succeeded" state, skip and return; if it exists in any other unexpected state, fail loud rather than silently overwriting. This makes retries safe.

See [examples.md#fail-fast-validation](../examples.md#fail-fast-validation).

# Setup and teardown

The deciding question is whether cleanup must run **unconditionally**, no matter what happened upstream. That's the entire value `@task.teardown` provides, and it's also its limit.

- **Use `@task.teardown` only when the resource must always be cleaned up, full stop.** Pair a `@task.setup` with a `@task.teardown` (`.as_setup()` / `.as_teardown(setups=...)`) for a resource (eg. a temp table) that has no legitimate reason to survive the run, regardless of whether the work between them succeeded, failed, or was skipped. Don't reach for a manual try/finally or a `trigger_rule="all_done"` cleanup task to get this behavior - `@task.teardown` is built for exactly this.
- **The moment cleanup becomes conditional on anything, don't use `@task.teardown` at all - route it with a plain `@task.branch` instead.** If teardown should be withheld under some condition (a verification check failed and the resource should be preserved for inspection, the DAG was triggered manually and the resource is meant to be reused, etc), that decision belongs in an ordinary branch task naming which downstream `task_id` to run - not inside a `@task.teardown`. Do not bake a condition into a teardown (e.g. `AirflowSkipException` from inside it).

See [examples.md#setup-and-teardown](../examples.md#setup-and-teardown).

# Exception handling

- Default to letting a task throw. An uncaught exception fails the task instance, which triggers Airflow's own retry/alerting machinery.
- Don't wrap a task body in a broad `try/except Exception` that logs and swallows the error to keep it "green" - that hides the failure from retries, alerting, and run history all at once.
- Only catch a narrow, specifically-typed exception, and only when there's a real decision to make with it - re-raise unless you're doing one of:
    - The idempotent-resource-creation check from "Fail-fast validation," where the exception type itself is what signals "doesn't exist yet."
    - Recording a genuinely expected, non-fatal condition as a result (e.g. one item in a batch hit a known transient error) - only if it's logged and surfaced in the return value, not silently dropped.
- Never catch-log-continue on an exception type you didn't anticipate (bare `except Exception` or `except:`) - if you don't know what it means, you don't know it's safe to continue past.

See [examples.md#exception-handling](../examples.md#exception-handling).

# Logging

- Log every decision the DAG's own logic makes, not just errors: which branch a gate took and why, which mode a run resolved to, what got selected/skipped and on what basis. A reader should be able to reconstruct "what did this run decide to do" from the logs alone.
- Log the outcome of each significant step - what succeeded, what failed, what was skipped - especially in a batch loop, where per-item results would otherwise be invisible until the whole task's return value.
- Use the module-level `logger = logging.getLogger(__name__)`, not print or the root logger.
- Log before raising, when the exception message alone won't carry enough context.

The branching, fail-fast, and setup/teardown examples in [examples.md](../examples.md) all demonstrate this pattern in context.

# Params, config, and constants

- Declare `Param` with the full validation surface available: `type=["string", "null"]` for optional params, `enum=[...]` for closed choices, `pattern=r"..."` for format-constrained strings, `format="date"`, and a `title`. Build an `enum` from a module constant, so the Param and the code cannot drift apart.
- Read params inside the task with `get_current_context()["params"]`, not as task arguments.
- Pull static config into named module-level constants. Don't call `Variable.get()` (or fetch a Connection) at module scope - DAG files are re-parsed repeatedly, so a parse-time call means repeated metadata-DB/secrets-backend hits. Read Variables inside task runtime code, or via templated `{{ var.value.KEY }}` / `{{ var.json.KEY }}` in operator kwargs.
- Name magic strings as SCREAMING_SNAKE module constants instead of repeating literals.
- Distinguish manual vs. scheduled runs explicitly (`context["dag_run"].run_type`) and only honor param overrides on manual runs.

See [examples.md#params-config-and-constants](../examples.md#params-config-and-constants).

# XCom

- Inside a task body: `get_current_context()["task_instance"].xcom_pull(task_ids="...")` - use this (instead of a plain TaskFlow argument) when a task needs to join/aggregate the XComs of several upstream (often mapped or branched) task instances into one result.
- Inside operator kwargs (e.g. `TriggerDagRunOperator.conf`): the Jinja form, `"{{ ti.xcom_pull(task_ids='plan_run')['run_id'] }}"`.
- `@task(multiple_outputs=True)` when a task's dict return should unpack into multiple named XComs instead of one blob. Never feed one of those named XComs to `.expand()` - see "Expand only over a plain return value" below.
- Don't push/pull a value through XCom if it can instead be read or computed directly from `get_current_context()` in the consumer - threading it through XCom adds a needless dependency edge and a serialized copy for something already available for free.
- Same reasoning, different source: config values (a connection id, a constant) belong in a Variable or module-level constant, read directly by whichever task needs them - not pushed by an earlier task just so a later one can pull it.
- Push only what the next task actually consumes.
- One XCom, one clear piece of data. If a task's return dict is turning into a general-purpose bag, split it into separate named XComs with `multiple_outputs=True`.

# TaskGroups

- Use the `@task_group` decorator, not the `task_group=` operator kwarg (silently ignores the group's `default_args`) and not the raw `TaskGroup(...)` context-manager form.
- Give complex groups a `tooltip` describing their purpose.
- A group owns the dependencies between its own internal tasks - wire them with `>>` inside the `@task_group` function. Only the group's external inputs/outputs should cross the group boundary.

See [examples.md#taskgroups](../examples.md#taskgroups).

# Mapped task groups

Use `group.expand(arg=list_task())` to run a chain of tasks once per element, when instances may overlap (for the strict one-at-a-time case see "Serializing mapped instances").

- Set `tooltip=` on `@task_group`. Without it, Airflow uses the function's whole docstring as the UI tooltip (`airflow/sdk/definitions/decorators/task_group.py`, `if self.function.__doc__ and not task_group.tooltip`).
- A verify or wait step inside a mapped group MUST be a TaskFlow sensor: `@task.sensor(mode="reschedule", poke_interval=..., timeout=...)` that returns `PokeReturnValue(is_done=..., xcom_value=...)`. Do not use a `time.sleep` loop (see "Retries and backoff"): it holds a worker slot for each mapped instance. In a poke, treat a transient HTTP error as "not done yet" until the timeout. A sensor timeout fails the task without a retry.
- Set `max_active_tis_per_dag` on each task inside the group. The group has no limit of its own.
- A skip inside the group (`AirflowSkipException`) skips the downstream tasks of that group instance only. Other instances continue. Use this when one step finds nothing to do.
- A fan-in task after the group sets `trigger_rule="all_done"`, so it runs when some instances skip or fail.
- Pull the group's results with the prefixed task id: `xcom_pull(task_ids=["item_group.submit_job"])`. A skipped instance gives `None`. Drop the `None` entries.

See [examples.md#mapped-task-groups](../examples.md#mapped-task-groups).

# Cross-DAG triggering

`TriggerDagRunOperator` triggers and blocks on another DAG's run.

Do not combine `reset_dag_run=True` with `deferrable=True`. Use `wait_for_completion=True` with `poke_interval` instead.

- Bug: apache/airflow#57756, "Deferrable mode of TriggerDagRunOperator stays stuck if used with reset_dag_run". Reported on Airflow 3.1.1 with `apache-airflow-providers-standard` 1.9.0.
- Symptom: with a fixed `trigger_run_id`, `wait_for_completion=True`, `deferrable=True` and `reset_dag_run=True`, the task stays in the deferred state forever after a clear and rerun.
- Cause (from the fix PR): after the reset, the operator computes a new `logical_date`, but the cleared run keeps its original `logical_date`. The trigger filters on the new date, finds no run, and waits forever.
- Fix: apache/airflow#57968, merged to `main` on 2025-11-14. The first release that contains it is not confirmed. Before you remove this rule for a deployment, confirm that the installed Airflow contains #57968: `_handle_trigger_dag_run` in `task_runner.py` must pass `execution_dates=None` when `run_ids` is set. Set `trigger_run_id` deterministically up front (Airflow 3 never pushes the child's run id back via XCom) when a downstream task needs to look the child run up later.

`reset_dag_run` decides what happens if that deterministic run id already exists - three materially different operational policies, pick deliberately:

- `reset_dag_run=True` - clear and re-run the existing run ("this trigger should always produce a fresh run for this id").
- `reset_dag_run=False` (default) - fail if the run id already exists (a duplicate trigger is a bug you want surfaced).
- Reattach instead of triggering - check for an existing run first and only call `TriggerDagRunOperator` if none exists ("join the existing run rather than reset or fail").

See [examples.md#cross-dag-triggering](../examples.md#cross-dag-triggering).

# Sensors

Prefer a purpose-built deferrable operator/sensor when one exists and the deployment supports deferral (a triggerer running) - it frees the worker slot entirely instead of just rescheduling it. When writing a custom `@task.sensor`, prefer `mode="reschedule"` over the default poke mode for any wait that shouldn't occupy a worker slot continuously: `@task.sensor(poke_interval=60, timeout=..., mode="reschedule")`. Express `timeout` via a named constant, and keep `poke_interval` conservative (roughly `>= 60s`) in reschedule mode - too-frequent rescheduling puts pressure on the scheduler.

For any task that needs an external resource (cluster, instance, table, file, run), use this chain of separate tasks. Never wait inside the create or use task.

1. Check - read current state. If the resource exists in a ready state, skip creation (branch or `AirflowSkipException`). If it exists in an unexpected state, fail loud (see "Fail-fast validation").
2. Create - one idempotent `@task` that only issues the create call and returns the resource id.
3. Wait - a deferrable sensor (`deferrable=True`) when a purpose-built one exists; otherwise `@task.sensor(..., mode="reschedule")`. The sensor returns `True` only when the resource is ready.
4. Use - downstream tasks consume the resource after the sensor succeeds.

```python
@task.branch
def choose_cluster_action() -> str:
    cluster_state = client.describe_cluster(CLUSTER_ID)  # None if absent
    if cluster_state is None:
        return "create_cluster"
    if cluster_state == "available":
        return "wait_for_cluster_available"
    raise AirflowFailException(f"Cluster {CLUSTER_ID} in unexpected state {cluster_state}")

@task
def create_cluster() -> None:
    client.create_cluster(CLUSTER_ID)

@task.sensor(poke_interval=60, timeout=CLUSTER_WAIT_TIMEOUT_SECONDS, mode="reschedule",
             trigger_rule="none_failed_min_one_success")
def wait_for_cluster_available() -> bool:
    return client.describe_cluster(CLUSTER_ID) == "available"

@task
def load_orders() -> None: ...

cluster_action = choose_cluster_action()
cluster_created = create_cluster()
cluster_available = wait_for_cluster_available()
cluster_action >> [cluster_created, cluster_available]
cluster_created >> cluster_available >> load_orders()
```

# Documentation

Set a short `description` plus a `doc_md` containing the full DAG documentation.

Keep the two separate:

- `description` is the one-line summary shown in the Airflow DAG list.
- `doc_md` contains the operational documentation for the DAG.

`doc_md` uses these headings, in this order, where applicable:

- **Purpose** - what the DAG does and why it exists.
- **How it works** (or **Task flow**) - the tasks in run order, with what each reads, writes and checks. Include side effects (tables, files, APIs, messages) and dependencies (connections, variables, external services, upstream DAGs).
- **How to run it** - supported Airflow params, expected values, and manual-trigger behaviour.
- **Failure modes** - which task fails or skips, why, and the retry and idempotency behaviour. Name the task in each entry.

See [examples.md#documentation](../examples.md#documentation) for a full DAG with all these sections.

# .partial() + .expand(): passing extra params to a mapped task

A mapped task's signature often needs more than the expanded element - `.expand()` alone only supplies the varying value. `.partial(**fixed_kwargs)` supplies the rest: every mapped instance gets the same `fixed_kwargs` plus its own value for whatever `.expand()` maps. Pre-filter/validate the input list before expanding - mapping over an unfiltered or unbounded list creates one task instance per element, so a bad or huge input list becomes an uncontrolled fan-out.

See [examples.md#partial--expand](../examples.md#partial--expand).

# Mapping over a computed list

- Cross product of 2 lists: `.expand(shop=shops, month=months)` makes one instance per pair.
- Irregular set, or several values per instance: make the upstream task return a list of dicts, one per instance, and use `.expand_kwargs(list_task())`. Each dict key must match an argument name of the mapped task. Use it when the set is not a full product (for example, months in which a shop is inactive).
- Airflow refuses to map more instances than `core.max_map_length`. In the list task, compare the length with a `MAX_MAP_LENGTH` constant and raise `AirflowFailException`. State the limit and how to shorten the input. This fails at the source with a clear message, not later in the mapped task. Keep the constant equal to the deployment setting.

See [examples.md#mapping-over-a-computed-list](../examples.md#mapping-over-a-computed-list).

# Worker resources and timeouts

- Set `execution_timeout` on every task that can hang or run long. Without it, a stuck instance holds its slot indefinitely. Choose a value above the slowest observed run.
- When the default worker pod is too small, set `executor_config` with a `pod_override` for the mapped task that needs more. Define the override once as a module constant with a comment that gives the reason. The container name must be `base`.
- Pair a larger pod with `max_active_tis_per_dag`, and comment the memory per pod. This bounds the total memory of the DAG.

See [examples.md#worker-resources-and-timeouts](../examples.md#worker-resources-and-timeouts).

# Expand only over a plain return value

`.expand()` maps only over an upstream task's default `return_value` XCom. Subscripting a task's output (`plan["items"]`) does not index into the dict at run time; it references the XCom stored under the custom key `items`, whether that key came from `multiple_outputs=True` or not. The DAG then fails to import with `ValueError: cannot map over XCom with custom key 'items' from <Task(...)>`, so no run of that DAG is scheduled until it is fixed.

When a planning task produces both the list to map over and other data:

- Preferred: keep one dict `return_value` (`multiple_outputs=False`) and add a small extract task that takes the whole dict as a TaskFlow argument and returns `plan["items"]`; expand over the extract task. Every consumer takes the whole dict as an argument and reads its own key, so all data flows through TaskFlow arguments and nothing touches the context. The cost is one short extra task per run.
- Alternative, when an extra task is not wanted: return the list itself and push the other data under its own key with `get_current_context()["task_instance"].xcom_push(key=..., value=...)`; the consumer pulls that key. Push it on every path that returns, including early returns, or the consumer reads `None`.

The error appears at DAG import, not at run time, so a DAG import check before merge catches it; `py_compile` does not.

See [examples.md#expand-only-over-a-plain-return-value](../examples.md#expand-only-over-a-plain-return-value).

# Debugging via the REST API

Resolve credentials from a password manager - never hardcode them, never prompt the user to paste them. Airflow 3 auth is JWT via `POST /auth/token`, `/api/v1` is gone (`/api/v2`). Full auth flow and curl workflows (trigger a run, clear/retry a task instance, fetch logs, fetch an XCom) are in [reference.md](../reference.md).

**Guardrails: clearing/retrying task instances, deleting runs, and pausing DAGs are destructive - always confirm with the user before a non-dry-run/mutating call.**

# Docstrings

For any non-trivial task, the docstring documents its I/O contract, not just what it does. Use this format:

- A one-line summary.
- `Params:` what the task receives and consumes.
- `Returns:` what it returns.
- `Throws:` each exception and its condition.
- `Side effects:` what it writes or deletes, and why a retry is safe. Omit the line for a read-only task.

```python
@task
def enrich_orders(orders: List[Dict], users: Dict) -> dict:
    """Enriches orders with user data
    Params:
    - orders: List[Dict]
    - users: Dict -> for each user we consume only user_id, rest is passed because it is needed in return
    Returns:
    - enriched_order: List[Dict] -> orders joined with users on user_id
    Throws:
    - AirflowFailException if order has user_id not found in users
    Side effects: none
    """
    ...
```

See [examples.md#docstrings](../examples.md#docstrings) for a full multi-task chain showing how these contracts connect across tasks.
