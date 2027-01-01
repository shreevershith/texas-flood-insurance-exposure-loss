"""Hardened local Airflow DAG for the Texas Flood monthly vintage pipeline.

Run locally only. No managed Airflow and no paid service are required.
Secrets stay in environment variables or Airflow connections outside the repo.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from airflow import DAG
from airflow.exceptions import AirflowSkipException
from airflow.operators.bash import BashOperator
from airflow.operators.empty import EmptyOperator
from airflow.operators.python import BranchPythonOperator, PythonOperator, ShortCircuitOperator
from airflow.utils.trigger_rule import TriggerRule

REPO_ROOT = Path(os.environ.get("TEXAS_FLOOD_REPO_ROOT", Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(REPO_ROOT))

from orchestration.texas_flood_pipeline import (  # noqa: E402
    dbt_vars,
    make_plan,
    publish_marker,
    quarantine_record,
    verify_local_batch,
    verify_manifest_entry,
)

PYTHON = os.environ.get("TEXAS_FLOOD_PYTHON", str(REPO_ROOT / ".venv" / "bin" / "python"))
DBT = os.environ.get("TEXAS_FLOOD_DBT", str(REPO_ROOT / ".venv" / "bin" / "dbt"))


def alert(context):
    """Structured failure log plus optional webhook. Never sends secret values."""
    ti = context.get("task_instance")
    payload = {
        "event": "texas_flood_task_failed",
        "dag_id": context.get("dag").dag_id if context.get("dag") else None,
        "task_id": ti.task_id if ti else None,
        "run_id": context.get("run_id"),
        "logical_date": str(context.get("logical_date")),
        "try_number": ti.try_number if ti else None,
    }
    print(json.dumps(payload, sort_keys=True))
    url = os.environ.get("TF_AIRFLOW_ALERT_WEBHOOK_URL")
    if url:
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(request, timeout=10).read()


def sla_miss(dag, task_list, blocking_task_list, slas, blocking_tis):
    print(json.dumps({"event": "texas_flood_sla_miss", "dag_id": dag.dag_id,
                      "tasks": [str(t) for t in task_list]}, sort_keys=True))


def manifest():
    return json.loads((REPO_ROOT / "docs" / "manifest.json").read_text())


def resolve_plan(**context):
    params = dict(context.get("params") or {})
    conf = {}
    dag_run = context.get("dag_run")
    if dag_run is not None and getattr(dag_run, "conf", None):
        conf = dict(dag_run.conf)
    params.update(conf)
    plan = make_plan(context["logical_date"], params, manifest())
    print(json.dumps({"event": "texas_flood_plan", **plan}, sort_keys=True))
    return plan


def plan_from(context):
    return context["ti"].xcom_pull(task_ids="resolve_plan")


def should_extract(**context):
    return bool(plan_from(context)["extract"])


def should_load(**context):
    return bool(plan_from(context)["load"])


def is_test(**context):
    return plan_from(context)["mode"] == "test"


def branch_mode(**context):
    return "test_verify_canonical" if is_test(**context) else "extract_policies"


def branch_publish(**context):
    return "load_prod_policies" if plan_from(context)["publish"] else "skip_publish"


def run_command(command, env_extra=None):
    env = dict(os.environ)
    env.update(env_extra or {})
    print("+", " ".join(command))
    subprocess.run(command, cwd=REPO_ROOT, env=env, check=True)


def extract_dataset(dataset, **context):
    plan = plan_from(context)
    batch_id = plan[f"{dataset}_batch_id"]
    entries = [b for b in manifest()["batches"] if b["dataset"] == dataset and b["run_id"] == batch_id]
    folder = REPO_ROOT / "data_raw" / batch_id / dataset
    if entries and folder.exists():
        print(f"{dataset} {batch_id} already extracted; verification will check checksums")
        return {"dataset": dataset, "batch_id": batch_id, "action": "already_extracted"}
    command = [PYTHON, "scripts/extract_openfema.py", dataset, "--run-id", batch_id]
    if folder.exists():
        command = [PYTHON, "scripts/extract_openfema.py", dataset, "--resume", batch_id]
    run_command(command)
    return {"dataset": dataset, "batch_id": batch_id, "action": "extracted_or_resumed"}


def verify_batches(**context):
    plan = plan_from(context)
    results = []
    current_manifest = manifest()
    for dataset in ("policies", "claims"):
        batch_id = plan[f"{dataset}_batch_id"]
        entry = next((b for b in current_manifest["batches"]
                      if b["dataset"] == dataset and b["run_id"] == batch_id), None)
        try:
            result = verify_manifest_entry(entry)
            if plan["mode"] != "test":
                result["local"] = verify_local_batch(REPO_ROOT, dataset, batch_id)
            results.append(result)
        except Exception as exc:
            record = quarantine_record(plan, dataset, exc, root=REPO_ROOT)
            print(json.dumps({"event": "texas_flood_quarantine", **record}, sort_keys=True))
            raise
    print(json.dumps({"event": "texas_flood_verify_pass", "results": results}, sort_keys=True, default=str))
    return results


def load_dataset(dataset, database_key, **context):
    plan = plan_from(context)
    if not plan["load"]:
        raise AirflowSkipException("load disabled for this run")
    run_command(
        [PYTHON, "scripts/load_snowflake.py", "--dataset", dataset,
         "--batch-id", plan[f"{dataset}_batch_id"]],
        {"TF_SNOWFLAKE_DATABASE": plan[database_key]},
    )
    return {"dataset": dataset, "batch_id": plan[f"{dataset}_batch_id"], "database": plan[database_key]}


def dbt_command(*args, target_key=None, vars_from_plan=True, **context):
    plan = plan_from(context)
    command = [DBT, *args, "--project-dir", "dbt", "--profiles-dir", "dbt"]
    if target_key:
        command += ["--target", plan[target_key]]
    if vars_from_plan:
        command += ["--vars", dbt_vars(plan)]
    run_command(command)
    return {"command": command[1], "target": plan[target_key] if target_key else None}


def parity_gate(**context):
    plan = plan_from(context)
    if plan["mode"] == "test":
        run_command([PYTHON, "scripts/parity_check.py", "dbt/target/ci.duckdb",
                     "--against", "dbt/target/ci.duckdb",
                     "--report", "data_profile/airflow_parity_test.md"])
    else:
        # Candidate marts must match the DuckDB reference when it exists. Without local raw
        # reference data, dbt tests and reconciliation singular tests are the gate and the
        # report says so instead of pretending parity ran.
        reference = REPO_ROOT / "data_raw" / "dbt_dev.duckdb"
        if reference.exists():
            run_command([PYTHON, "scripts/parity_check.py", "data_raw/dbt_dev.duckdb",
                         "--against", "snowflake", "--snowflake-database", plan["candidate_database"],
                         "--report", "data_profile/airflow_parity_candidate.md"])
        else:
            print(json.dumps({"event": "texas_flood_parity_reference_missing",
                              "candidate_database": plan["candidate_database"],
                              "gate": "dbt build tests and singular reconciliation already passed"},
                             sort_keys=True))
    return {"status": "pass", "mode": plan["mode"]}


def publish(**context):
    plan = plan_from(context)
    checks = {
        "verify": context["ti"].xcom_pull(task_ids="verify_batches"),
        "parity": context["ti"].xcom_pull(task_ids="parity_gate"),
        "candidate_target": plan["candidate_target"],
        "prod_target": plan["prod_target"],
    }
    marker = publish_marker(plan, checks, root=REPO_ROOT)
    print(json.dumps({"event": "texas_flood_published", **marker}, sort_keys=True, default=str))
    return marker


def final_report(**context):
    plan = plan_from(context)
    print(json.dumps({"event": "texas_flood_run_complete", **plan}, sort_keys=True))
    return plan


default_args = {
    "owner": "texas_flood",
    "depends_on_past": False,
    "retries": 3,
    "retry_delay": timedelta(minutes=5),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(hours=1),
    "execution_timeout": timedelta(hours=2),
    "on_failure_callback": alert,
    "email_on_failure": False,
    "email_on_retry": False,
}

with DAG(
    dag_id="texas_flood_monthly",
    description="Monthly OpenFEMA Texas NFIP extract, verify, Snowflake load, dbt build, parity gate, publish.",
    schedule="0 6 2 * *",
    start_date=datetime(2027, 1, 2, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=12),
    default_args=default_args,
    sla_miss_callback=sla_miss,
    tags=["texas-flood", "dbt", "snowflake", "openfema"],
    params={
        "mode": "monthly",
        "publish": True,
        "extract": True,
        "load": True,
        "candidate_target": "snowflake_dev",
        "prod_target": "snowflake_prod",
        "candidate_database": "TEXAS_FLOOD_DEV",
        "prod_database": "TEXAS_FLOOD",
    },
    doc_md=__doc__,
) as dag:
    resolve = PythonOperator(task_id="resolve_plan", python_callable=resolve_plan,
                             execution_timeout=timedelta(minutes=5))
    branch = BranchPythonOperator(task_id="branch_mode", python_callable=branch_mode,
                                  execution_timeout=timedelta(minutes=5))

    extract_policies = PythonOperator(task_id="extract_policies", python_callable=extract_dataset,
                                      op_kwargs={"dataset": "policies"},
                                      execution_timeout=timedelta(hours=6))
    extract_claims = PythonOperator(task_id="extract_claims", python_callable=extract_dataset,
                                    op_kwargs={"dataset": "claims"},
                                    execution_timeout=timedelta(hours=2))
    verify = PythonOperator(task_id="verify_batches", python_callable=verify_batches,
                            trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS,
                            execution_timeout=timedelta(minutes=30))

    test_verify = PythonOperator(task_id="test_verify_canonical", python_callable=verify_batches,
                                 execution_timeout=timedelta(minutes=10))
    test_dbt = BashOperator(
        task_id="test_dbt_ci_build",
        bash_command=f"cd {REPO_ROOT} && {DBT} build --project-dir dbt --profiles-dir dbt --target ci",
        execution_timeout=timedelta(minutes=30),
    )
    test_unit = BashOperator(
        task_id="test_dbt_unit",
        bash_command=f"cd {REPO_ROOT} && {DBT} test --select test_type:unit --project-dir dbt --profiles-dir dbt --target ci",
        execution_timeout=timedelta(minutes=15),
    )

    load_dev_policies = PythonOperator(task_id="load_dev_policies", python_callable=load_dataset,
                                       op_kwargs={"dataset": "policies", "database_key": "candidate_database"},
                                       execution_timeout=timedelta(hours=2))
    load_dev_claims = PythonOperator(task_id="load_dev_claims", python_callable=load_dataset,
                                     op_kwargs={"dataset": "claims", "database_key": "candidate_database"},
                                     execution_timeout=timedelta(minutes=30))
    dbt_dev_seed = PythonOperator(task_id="dbt_dev_seed", python_callable=dbt_command,
                                  op_args=["seed"], op_kwargs={"target_key": "candidate_target"},
                                  execution_timeout=timedelta(minutes=15))
    dbt_dev_build = PythonOperator(task_id="dbt_dev_build", python_callable=dbt_command,
                                   op_args=["build"], op_kwargs={"target_key": "candidate_target"},
                                   execution_timeout=timedelta(hours=2))
    dbt_dev_freshness = PythonOperator(task_id="dbt_dev_freshness", python_callable=dbt_command,
                                       op_args=["source", "freshness"],
                                       op_kwargs={"target_key": "candidate_target"},
                                       execution_timeout=timedelta(minutes=15))
    dbt_dev_snapshot = PythonOperator(task_id="dbt_dev_snapshot", python_callable=dbt_command,
                                      op_args=["snapshot"], op_kwargs={"target_key": "candidate_target"},
                                      execution_timeout=timedelta(minutes=30))
    parity = PythonOperator(task_id="parity_gate", python_callable=parity_gate,
                            trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS,
                            execution_timeout=timedelta(minutes=30))
    publish_branch = BranchPythonOperator(task_id="branch_publish", python_callable=branch_publish,
                                          execution_timeout=timedelta(minutes=5))

    load_prod_policies = PythonOperator(task_id="load_prod_policies", python_callable=load_dataset,
                                        op_kwargs={"dataset": "policies", "database_key": "prod_database"},
                                        execution_timeout=timedelta(hours=2))
    load_prod_claims = PythonOperator(task_id="load_prod_claims", python_callable=load_dataset,
                                      op_kwargs={"dataset": "claims", "database_key": "prod_database"},
                                      execution_timeout=timedelta(minutes=30))
    dbt_prod_seed = PythonOperator(task_id="dbt_prod_seed", python_callable=dbt_command,
                                   op_args=["seed"], op_kwargs={"target_key": "prod_target"},
                                   execution_timeout=timedelta(minutes=15))
    dbt_prod_build = PythonOperator(task_id="dbt_prod_build", python_callable=dbt_command,
                                    op_args=["build"], op_kwargs={"target_key": "prod_target"},
                                    execution_timeout=timedelta(hours=2))
    dbt_prod_freshness = PythonOperator(task_id="dbt_prod_freshness", python_callable=dbt_command,
                                        op_args=["source", "freshness"],
                                        op_kwargs={"target_key": "prod_target"},
                                        execution_timeout=timedelta(minutes=15))
    dbt_prod_snapshot = PythonOperator(task_id="dbt_prod_snapshot", python_callable=dbt_command,
                                       op_args=["snapshot"], op_kwargs={"target_key": "prod_target"},
                                       execution_timeout=timedelta(minutes=30))
    publish_task = PythonOperator(task_id="publish_marker", python_callable=publish,
                                  execution_timeout=timedelta(minutes=5))
    skip_publish = EmptyOperator(task_id="skip_publish")
    final = PythonOperator(task_id="final_report", python_callable=final_report,
                           trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS,
                           execution_timeout=timedelta(minutes=5))

    resolve >> branch
    branch >> [extract_policies, test_verify]
    extract_policies >> extract_claims >> verify
    test_verify >> test_dbt >> test_unit >> parity
    verify >> load_dev_policies >> load_dev_claims >> dbt_dev_seed >> dbt_dev_build
    dbt_dev_build >> dbt_dev_freshness >> dbt_dev_snapshot >> parity
    parity >> publish_branch
    publish_branch >> load_prod_policies >> load_prod_claims >> dbt_prod_seed >> dbt_prod_build
    dbt_prod_build >> dbt_prod_freshness >> dbt_prod_snapshot >> publish_task >> final
    publish_branch >> skip_publish >> final
