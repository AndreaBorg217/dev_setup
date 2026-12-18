# Examples

Full runnable code for each pattern in [SKILL.md](SKILL.md). Section headers match SKILL.md so the links resolve.

## Serializing mapped instances

Default - keep the steps as Airflow tasks and expand their TaskGroup:

```python
@task()
def create_table(table_name: str) -> None:
    ...

@task()
def verify_table(table_name: str) -> None:
    ...

@task()
def drop_table(table_name: str) -> None:
    ...

@task_group
def table_lifecycle(table_name: str) -> None:
    created = create_table(table_name)
    verified = verify_table(table_name)
    dropped = drop_table(table_name)
    created >> verified >> dropped

table_lifecycle.expand(table_name=build_table_names())
```

This gives each mapped instance its own `create[i] >> verify[i] >> drop[i]` chain while allowing different instances to overlap. That is the expected Airflow behavior and should be preserved unless the workflow specifically requires the cross-instance dependency `drop[0] >> create[1]`.

Exception - only when one entire logical instance must finish before another starts, collapse the steps into helper functions inside one throttled mapped task:

```python
def _create_table(table_name: str) -> None:
    ...

def _verify_table(table_name: str) -> None:
    ...

def _drop_table(table_name: str) -> None:
    ...

@task(
    max_active_tis_per_dag=1,
    retries=0,
)
def run_table_lifecycle(table_name: str) -> None:
    _create_table(table_name)
    _verify_table(table_name)
    _drop_table(table_name)

run_table_lifecycle.expand(table_name=build_table_names())
```

Do not use this workaround for ordinary dependency ordering, grouping, resource limits, retries, or cleanup. Keep separate Airflow tasks and use the corresponding native mechanisms for those concerns.

## Branching and gating

```python
@task.branch
def choose_processing_path() -> str:
    context = get_current_context()
    decision = "fast_path" if context["params"].get("small_batch") else "full_path"
    logger.info(f"choose_processing_path: small_batch={context['params'].get('small_batch')} -> {decision}")
    return decision

@task(trigger_rule="none_failed_min_one_success")
def join_after_branch() -> None:
    context = get_current_context()
    result = context["task_instance"].xcom_pull(task_ids=["fast_path", "full_path"])
    ...

choose_processing_path() >> [fast_path(), full_path()] >> join_after_branch()
```

## Fail-fast validation

```python
@task
def ensure_resource_created(resource_name: str) -> None:
    existing = get_resource(resource_name)
    if existing is not None:
        if existing["status"] not in EXPECTED_TERMINAL_STATES:
            raise AirflowFailException(
                f"Resource '{resource_name}' already exists in unexpected "
                f"status '{existing['status']}'; refusing to proceed."
            )
        return
    create_resource(resource_name)
```

## Setup and teardown

Unconditional cleanup - pair `@task.setup` with `@task.teardown`:

```python
@task.setup
def create_temp_table() -> str:
    context = get_current_context()
    table_name = f"tmp_{context['ts_nodash']}"
    ...
    return table_name

@task.teardown
def drop_temp_table(table_name: str) -> None:
    ...

table_name = create_temp_table()
work = do_work(table_name)
table_name >> work >> drop_temp_table(table_name).as_teardown(setups=table_name)
```

Conditional cleanup - route with `@task.branch` instead, never a conditional `@task.teardown`:

```python
@task.branch
def choose_teardown_path() -> str:
    context = get_current_context()
    is_manual = context["dag_run"].run_type == DagRunType.MANUAL
    verification_passed = context["ti"].xcom_pull(task_ids="verify")
    decision = "drop_temp_table" if (not is_manual and verification_passed) else "preserve_temp_table"
    logger.info(
        f"choose_teardown_path: is_manual={is_manual}, "
        f"verification_passed={verification_passed} -> {decision}"
    )
    return decision

@task
def drop_temp_table(table_name: str) -> None:
    drop_table(table_name)

@task
def preserve_temp_table(table_name: str) -> None:
    logger.info(f"preserve_temp_table: leaving {table_name} in place for inspection")

choose_teardown_path() >> [drop_temp_table(table_name), preserve_temp_table(table_name)]
```

## Exception handling

```python
logger = logging.getLogger(__name__)

@task
def process_batch(items: list) -> dict:
    skipped = []
    for item in items:
        try:
            handle(item)
        except KnownTransientError as e:
            logger.warning(f"{item}: transient error, recording as skipped: {e}")
            skipped.append(item)
        # anything else propagates and fails the task instance
    return {"skipped": skipped}
```

## Params, config, and constants

```python
ORDER_STATUSES: List[str] = ["new", "shipped"]

params={
    "date_from": Param(None, type=["null", "string"], format="date", title="From (inclusive)"),
    "statuses": Param(
        [],
        type="array",
        items={"type": "string", "enum": ORDER_STATUSES},
        title="Statuses",
        description="Leave empty for all statuses.",
    ),
},

@task
def list_statuses() -> List[str]:
    selected_statuses = get_current_context()["params"]["statuses"]
    return selected_statuses or ORDER_STATUSES
```

## TaskGroups

```python
@task_group(tooltip="Fetch and validate one source's data")
def ingest_source(source: str):
    raw = fetch(source)
    validate(raw)
```

## Mapped task groups

```python
@task(max_active_tis_per_dag=4)  # each call hits the same API
def prepare_item(item: dict) -> dict: ...

@task(max_active_tis_per_dag=2)
def submit_job(prepared: dict) -> dict:
    """Raises AirflowSkipException when there is nothing to submit"""
    ...

@task.sensor(
    mode="reschedule",
    poke_interval=60,
    timeout=JOB_TIMEOUT_SECONDS,
    max_active_tis_per_dag=4,
)
def wait_for_job_done(submitted: dict) -> PokeReturnValue:
    try:
        is_done = client.is_job_done(submitted["job_id"])
    except requests.RequestException:
        is_done = False  # transient error: not done yet, retry at the next poke
    return PokeReturnValue(is_done=is_done, xcom_value=submitted)

@task_group(tooltip="Prepare one item, submit its job and wait for the job")
def item_group(item: dict) -> None:
    prepared = prepare_item(item)
    submitted = submit_job(prepared)
    wait_for_job_done(submitted)

@task(trigger_rule="all_done")
def send_submit_summary() -> None:
    pulled = get_current_context()["task_instance"].xcom_pull(
        task_ids=["item_group.submit_job"]
    )
    submitted_jobs = [job for job in pulled if job is not None]
    ...

item_runs = item_group.expand(item=list_items())
item_runs >> [record_summary(), send_submit_summary()]
```

A skip in `submit_job` skips `wait_for_job_done` of that instance only. `record_summary` also sets `trigger_rule="all_done"`.

## Cross-DAG triggering

```python
trigger_child = TriggerDagRunOperator(
    task_id="trigger_child",
    trigger_dag_id="child_dag",
    trigger_run_id="{{ ti.xcom_pull(task_ids='build_child_run_id') }}",
    logical_date="{{ logical_date }}",
    conf={"source_dag_id": DAG_ID},
    reset_dag_run=True,  # see reset_dag_run policy in SKILL.md
    wait_for_completion=True,
    poke_interval=300,
    allowed_states=["success"],
    failed_states=["failed"],
)
```

## Documentation

```python
with DAG(
    dag_id="orders_pipeline",
    description="Fetches, deduplicates, and loads new orders.",
    doc_md="""
## Purpose

Fetches orders from the Orders API, removes orders already present in the target table, and loads the remaining orders.

## How it works

1. `fetch_orders` reads the orders placed since `since` from the Orders API (connection `orders_api`).
2. `dedupe_orders` drops orders already in the target table (connection `orders_db`).
3. `load_orders` inserts the new orders. It is idempotent on `order_id`.

## How to run it

Trigger the DAG from the Airflow UI. Supported params:

- `since`: ISO date used as the lower bound when fetching orders.

## Failure modes

- `fetch_orders` fails if the Orders API returns a non-2xx response.
- `dedupe_orders` and `load_orders` fail on database errors. A retry does not create duplicate rows.
- `load_orders` is skipped when there are no new orders.
""",
    schedule="@daily",
    start_date=datetime(2026, 1, 1),
    catchup=False,
) as dag:
    ...
```

## .partial() + .expand()

```python
@task(map_index_template="{{ table }}")
def process_table(table: str, mode: str) -> None:
    ...

process_table.partial(mode="incremental").expand(table=["orders", "users", "payments"])
```

## Mapping over a computed list

```python
MAX_MAP_LENGTH: int = 1024  # must equal core.max_map_length of the deployment
BATCHES_PER_SHOP: int = 10

@task
def list_batches(shops: List[str], months: List[str]) -> List[Dict[str, Union[str, int]]]:
    batches = [
        {"shop": shop, "month": month, "batch": batch}
        for shop in shops
        for month in months
        for batch in range(BATCHES_PER_SHOP)
    ]
    if len(batches) > MAX_MAP_LENGTH:
        raise AirflowFailException(
            f"{len(batches)} batches exceed core.max_map_length {MAX_MAP_LENGTH}; use fewer shops or months"
        )
    return batches

@task(map_index_template="{{ shop }} {{ month }} {{ batch }}")
def process_batch(shop: str, month: str, batch: int) -> None: ...

@task(map_index_template="{{ shop }} {{ month }}")
def summarise_shop(shop: str, month: str) -> None: ...

process_batch.expand_kwargs(list_batches(shops, months)) >> summarise_shop.expand(shop=shops, month=months)
```

`expand_kwargs` maps one instance per dict. `expand` maps one instance per shop and month pair.

## Worker resources and timeouts

```python
# The default worker pod is too small to load a large file.
WORKER_MEMORY: str = "2Gi"  # largest observed input needs about 1.5Gi

EXECUTOR_CONFIG_LARGE_POD: Dict[str, k8s.V1Pod] = {
    "pod_override": k8s.V1Pod(
        spec=k8s.V1PodSpec(
            containers=[
                k8s.V1Container(
                    name="base",
                    resources=k8s.V1ResourceRequirements(
                        requests={"memory": WORKER_MEMORY}, limits={"memory": WORKER_MEMORY}
                    ),
                )
            ]
        )
    )
}
```

```python
@task(
    execution_timeout=pendulum.duration(minutes=30),  # slowest observed run is 10 minutes
    executor_config=EXECUTOR_CONFIG_LARGE_POD,
    max_active_tis_per_dag=3,  # each pod requests 2Gi
)
def load_file(file_name: str) -> None: ...
```

The import is `from kubernetes.client import models as k8s`.

## Expand only over a plain return value

Wrong - fails at DAG import with `cannot map over XCom with custom key 'chunks'`:

```python
@task(multiple_outputs=True)
def plan_chunks() -> dict:
    return {"chunks": [...], "summary": [...]}

plan = plan_chunks()
process_chunk.expand(chunk=plan["chunks"])
report(plan["summary"])
```

Preferred - one dict return value, an extract task for the mapped list, and TaskFlow arguments everywhere:

```python
@task(multiple_outputs=False)
def plan_chunks() -> dict:
    return {"chunks": [...], "summary": [...]}


@task
def extract_chunks(plan: dict) -> list:
    """Pass the chunks on as a plain return_value for expand()."""
    return plan["chunks"]


@task(trigger_rule="none_failed_min_one_success")
def report(plan: dict) -> list:
    return plan["summary"]


plan = plan_chunks()
processed = process_chunk.expand(chunk=extract_chunks(plan))
processed >> report(plan)
```

Alternative, without the extra task - the mapped list is the plain return value; the other data has its own key:

```python
@task
def plan_chunks() -> list:
    context = get_current_context()
    chunks, summary = [...], [...]
    context["task_instance"].xcom_push(key="summary", value=summary)
    return chunks


@task(trigger_rule="none_failed_min_one_success")
def report() -> list:
    return get_current_context()["task_instance"].xcom_pull(task_ids="plan_chunks", key="summary")


plan = plan_chunks()
processed = process_chunk.expand(chunk=plan)
[plan, processed] >> report()
```

In both, `none_failed_min_one_success` lets `report` run when the mapped list is empty (the mapped task is skipped), and still blocks it when any mapped instance fails.

## Docstrings

```python
@task
def fetch_orders(since: str) -> dict:
    """Fetches orders placed since the given date from the orders API
    Params:
    - since: str -> ISO date string
    Returns:
    - orders: List[Dict] -> raw orders returned by the API
    Throws:
    - AirflowFailException if the API returns a 4xx response other than 429
    - AirflowException, retried, if the API returns a 5xx or 429 response
    """
    ...

@task
def dedupe_orders(fetch_result: dict) -> dict:
    """Drops orders already present in the target table
    Params:
    - fetch_result: Dict -> consumes only `orders`, a list of raw order dicts
    Returns:
    - new_orders: List[Dict] -> orders not already present in the target table
    Throws:
    - Query failures propagate
    """
    ...

@task
def load_orders(dedupe_result: dict) -> None:
    """Inserts new orders into the target table
    Params:
    - dedupe_result: Dict -> consumes only `new_orders`, a list of orders to insert
    Returns:
    - None
    Throws:
    - AirflowSkipException if `new_orders` is empty
    Side effects: inserts rows into the target table. It uses an upsert (insert-or-ignore on order id),
    so retries after a partial failure do not create duplicates.
    """
    ...

fetched = fetch_orders(since="{{ ds }}")
load_orders(dedupe_orders(fetched))
```
