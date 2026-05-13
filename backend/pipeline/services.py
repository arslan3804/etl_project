import os
import requests


def trigger_airflow_dag(etl_run_id: int) -> str:
    airflow_url = os.environ.get("AIRFLOW_BASE_URL", "http://airflow-webserver:8080")
    username = os.environ.get("AIRFLOW_USERNAME", "admin")
    password = os.environ.get("AIRFLOW_PASSWORD", "admin")

    dag_id = "vk_wall_sync_dag"
    dag_run_id = f"manual_etl_run_{etl_run_id}"

    response = requests.post(
        f"{airflow_url}/api/v1/dags/{dag_id}/dagRuns",
        auth=(username, password),
        json={
            "dag_run_id": dag_run_id,
            "conf": {
                "etl_run_id": etl_run_id,
            },
        },
        timeout=15,
    )
    response.raise_for_status()

    return dag_run_id