from __future__ import annotations

import argparse
import os
import sys
import traceback

from db_utils import load_etl_run_config, update_etl_run_status
from kafka_producer import create_producer, publish_posts
from vk_wall_loader import collect_new_posts


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Load VK posts for one EtlRun and publish them to Kafka"
    )
    parser.add_argument("--etl-run-id", type=int, required=True)
    return parser.parse_args()


def run(etl_run_id: int) -> None:
    update_etl_run_status(
        etl_run_id,
        "running",
        mark_started=True,
        error_message="",
    )

    config = load_etl_run_config(etl_run_id)

    kafka_bootstrap_servers = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    kafka_topic = os.getenv("KAFKA_TOPIC", "vk_posts_raw")

    print(
        f"[INFO] ETL run {etl_run_id}: user_id={config['user_id']}, "
        f"owner_ids={config['owner_ids']}",
        file=sys.stderr,
    )

    posts = collect_new_posts(
        access_token=config["vk_token"],
        owner_ids=config["owner_ids"],
        user_id=config["user_id"],
        etl_run_id=etl_run_id,
    )

    if not posts:
        print("[INFO] No new posts to publish to Kafka", file=sys.stderr)
        return

    producer = create_producer(kafka_bootstrap_servers)

    try:
        published = publish_posts(
            producer=producer,
            topic=kafka_topic,
            posts=posts,
        )
    finally:
        producer.close()

    print(
        f"[INFO] Published {published} posts to Kafka topic '{kafka_topic}'",
        file=sys.stderr,
    )


def main() -> None:
    args = parse_args()

    try:
        run(args.etl_run_id)
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        try:
            update_etl_run_status(
                args.etl_run_id,
                "failed",
                error_message=str(exc),
                mark_finished=True,
            )
        finally:
            raise


if __name__ == "__main__":
    main()
