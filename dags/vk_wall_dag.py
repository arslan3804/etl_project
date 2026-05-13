from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import ShortCircuitOperator


SCHEDULED_RUN_IDS_FILE = "/opt/airflow/state/scheduled_vk_wall_run_ids.json"


def scheduled_has_posts_to_process() -> bool:
    """
    Scheduled producer пишет сюда список EtlRun, для которых реально были
    отправлены сообщения в Kafka. Если новых постов нет ни у кого, Spark
    можно не запускать.
    """
    path = Path(SCHEDULED_RUN_IDS_FILE)
    if not path.exists():
        return False

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False

    return bool(payload.get("published_run_ids"))


default_args = {
    "owner": "airflow",
    "start_date": datetime(2026, 4, 8),
    "retries": 1,
    "retry_delay": timedelta(minutes=1),
}


with DAG(
    dag_id="vk_wall_sync_dag",
    default_args=default_args,
    schedule_interval=None,
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    is_paused_upon_creation=True,
) as manual_dag:

    run_vk_kafka_producer_task = BashOperator(
        task_id="run_vk_kafka_producer",
        pool="etl_pool",
        bash_command=(
            "python /opt/airflow/src/run_vk_kafka_producer.py "
            "--etl-run-id '{{ dag_run.conf.get(\"etl_run_id\") }}'"
        ),
    )

    run_spark_vk_batch = BashOperator(
        task_id="run_spark_vk_batch",
        pool="etl_pool",
        bash_command=(
            "spark-submit "
            "--master spark://spark-master:7077 "
            "--packages org.apache.spark:spark-sql-kafka-0-10_2.13:4.0.2,org.postgresql:postgresql:42.7.3 "
            "/opt/airflow/spark_jobs/vk_posts_batch.py "
            "--etl-run-id '{{ dag_run.conf.get(\"etl_run_id\") }}'"
        ),
    )

    run_vk_kafka_producer_task >> run_spark_vk_batch


with DAG(
    dag_id="vk_wall_scheduled_sync_dag",
    default_args=default_args,
    schedule_interval="*/30 * * * *",
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    is_paused_upon_creation=True,
) as scheduled_dag:

    run_scheduled_vk_kafka_producer_task = BashOperator(
        task_id="run_scheduled_vk_kafka_producer",
        pool="etl_pool",
        bash_command=(
            "python /opt/airflow/src/run_scheduled_vk_kafka_producer.py "
            f"--run-ids-file {SCHEDULED_RUN_IDS_FILE} "
            "--airflow-dag-run-id '{{ dag_run.run_id }}'"
        ),
    )

    should_run_spark = ShortCircuitOperator(
        task_id="should_run_spark",
        python_callable=scheduled_has_posts_to_process,
    )

    run_spark_for_scheduled_batch = BashOperator(
        task_id="run_spark_for_scheduled_batch",
        pool="etl_pool",
        bash_command=(
            "spark-submit "
            "--master spark://spark-master:7077 "
            "--packages org.apache.spark:spark-sql-kafka-0-10_2.13:4.0.2,org.postgresql:postgresql:42.7.3 "
            "/opt/airflow/spark_jobs/vk_posts_batch.py "
            f"--run-ids-file {SCHEDULED_RUN_IDS_FILE}"
        ),
    )

    run_scheduled_vk_kafka_producer_task >> should_run_spark >> run_spark_for_scheduled_batch
