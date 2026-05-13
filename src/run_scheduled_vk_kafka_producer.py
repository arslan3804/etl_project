from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, List

from db_utils import (
    create_etl_run,
    load_scheduled_user_configs,
    update_etl_run_airflow_dag_run_id,
    update_etl_run_status,
)
from kafka_producer import create_producer, publish_posts
from vk_wall_loader import collect_new_posts


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Load VK posts for all active users and publish them to Kafka"
    )
    parser.add_argument(
        "--run-ids-file",
        required=True,
        help="Path to JSON file for exchanging created EtlRun ids with Spark task",
    )
    parser.add_argument(
        "--airflow-dag-run-id",
        default="",
        help="Current Airflow DAG Run id, stored in pipeline_etlrun.airflow_dag_run_id",
    )
    return parser.parse_args()


def write_run_ids_file(path: str, payload: Dict[str, Any]) -> None:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def run(run_ids_file: str, airflow_dag_run_id: str = "") -> None:
    kafka_bootstrap_servers = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    kafka_topic = os.getenv("KAFKA_TOPIC", "vk_posts_raw")

    # Сразу очищаем/перезаписываем файл, чтобы Spark не взял данные от прошлого запуска.
    output_payload: Dict[str, Any] = {
        "airflow_dag_run_id": airflow_dag_run_id,
        "created_run_ids": [],
        "published_run_ids": [],
        "published_counts": {},
        "failed_run_ids": [],
    }
    write_run_ids_file(run_ids_file, output_payload)

    user_configs = load_scheduled_user_configs()
    print(f"[INFO] Scheduled sync users found: {len(user_configs)}", file=sys.stderr)

    if not user_configs:
        return

    producer = create_producer(kafka_bootstrap_servers)

    try:
        for config in user_configs:
            user_id = int(config["user_id"])
            etl_run_id = create_etl_run(user_id=user_id, run_type="scheduled")

            output_payload["created_run_ids"].append(etl_run_id)
            output_payload["published_counts"][str(etl_run_id)] = 0
            write_run_ids_file(run_ids_file, output_payload)

            if airflow_dag_run_id:
                update_etl_run_airflow_dag_run_id(etl_run_id, airflow_dag_run_id)

            try:
                print(
                    f"[INFO] Scheduled ETL run {etl_run_id}: "
                    f"user_id={user_id}, owner_ids={config['owner_ids']}",
                    file=sys.stderr,
                )

                posts = collect_new_posts(
                    access_token=config["vk_token"],
                    owner_ids=config["owner_ids"],
                    user_id=user_id,
                    etl_run_id=etl_run_id,
                )

                if not posts:
                    update_etl_run_status(
                        etl_run_id,
                        "success",
                        total_posts=0,
                        error_message="",
                        mark_finished=True,
                    )
                    print(
                        f"[INFO] Scheduled ETL run {etl_run_id}: no new posts",
                        file=sys.stderr,
                    )
                    continue

                published = publish_posts(
                    producer=producer,
                    topic=kafka_topic,
                    posts=posts,
                )

                output_payload["published_run_ids"].append(etl_run_id)
                output_payload["published_counts"][str(etl_run_id)] = int(published)
                write_run_ids_file(run_ids_file, output_payload)

                print(
                    f"[INFO] Scheduled ETL run {etl_run_id}: "
                    f"published {published} posts to Kafka topic '{kafka_topic}'",
                    file=sys.stderr,
                )

            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                output_payload["failed_run_ids"].append(etl_run_id)
                write_run_ids_file(run_ids_file, output_payload)
                update_etl_run_status(
                    etl_run_id,
                    "failed",
                    error_message=str(exc),
                    mark_finished=True,
                )
                # Ошибка одного пользователя не должна ломать плановую загрузку остальных.
                continue

    finally:
        producer.close()


def main() -> None:
    args = parse_args()
    run(
        run_ids_file=args.run_ids_file,
        airflow_dag_run_id=args.airflow_dag_run_id,
    )


if __name__ == "__main__":
    main()
