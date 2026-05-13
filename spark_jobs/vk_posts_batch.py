from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import psycopg2
from psycopg2.extras import Json
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, from_json, max as spark_max
from pyspark.sql.types import LongType, StringType, StructField, StructType

TOPIC = os.getenv("KAFKA_TOPIC", "vk_posts_raw")
CONSUMER_NAME = os.getenv("KAFKA_CONSUMER_NAME", "vk_posts_batch_job")
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")

DB_HOST = os.getenv("DB_HOST", "warehouse-postgres")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "vk_warehouse")
DB_USER = os.getenv("DB_USER", "etl")
DB_PASSWORD = os.getenv("DB_PASSWORD", "etl")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read VK posts from Kafka and upsert them into PostgreSQL"
    )
    parser.add_argument(
        "--etl-run-id",
        type=int,
        required=False,
        help="Manual mode: process/update one EtlRun",
    )
    parser.add_argument(
        "--run-ids-file",
        required=False,
        help="Scheduled mode: JSON file created by run_scheduled_vk_kafka_producer.py",
    )
    args = parser.parse_args()

    if args.etl_run_id is None and not args.run_ids_file:
        parser.error("Either --etl-run-id or --run-ids-file is required")

    return args


def get_pg_connection():
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
    )


def update_etl_run_status(
    etl_run_id: int,
    status: str,
    *,
    total_posts: Optional[int] = None,
    error_message: Optional[str] = None,
    mark_finished: bool = False,
) -> None:
    assignments: List[str] = ["status = %s"]
    params: List[Any] = [status]

    if total_posts is not None:
        assignments.append("total_posts = %s")
        params.append(int(total_posts))

    if error_message is not None:
        assignments.append("error_message = %s")
        params.append(str(error_message)[:5000])

    if mark_finished:
        assignments.append("finished_at = NOW()")

    params.append(int(etl_run_id))

    query = f"""
    UPDATE pipeline_etlrun
    SET {', '.join(assignments)}
    WHERE id = %s
    """

    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
        conn.commit()


def ensure_metadata_tables() -> None:
    """
    vk_posts лучше создавать через Django migrations.
    Этот DDL оставлен как страховка, если Spark запустили вручную до миграций.
    """
    ddl = """
    CREATE TABLE IF NOT EXISTS vk_posts (
        id BIGSERIAL PRIMARY KEY,
        user_id BIGINT NOT NULL,
        owner_id BIGINT NOT NULL,
        post_id BIGINT NOT NULL,
        etl_run_id BIGINT,
        text TEXT,
        published_at BIGINT,
        likes_count BIGINT NOT NULL DEFAULT 0,
        comments_count BIGINT NOT NULL DEFAULT 0,
        reposts_count BIGINT NOT NULL DEFAULT 0,
        views_count BIGINT NOT NULL DEFAULT 0,
        raw_json JSONB,
        loaded_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        UNIQUE (user_id, owner_id, post_id)
    );

    CREATE TABLE IF NOT EXISTS kafka_offsets (
        consumer_name TEXT NOT NULL,
        topic_name TEXT NOT NULL,
        partition_id INT NOT NULL,
        next_offset BIGINT NOT NULL,
        updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        PRIMARY KEY (consumer_name, topic_name, partition_id)
    );
    """
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(ddl)
        conn.commit()


def load_saved_offsets() -> str:
    query = """
    SELECT partition_id, next_offset
    FROM kafka_offsets
    WHERE consumer_name = %s
      AND topic_name = %s
    ORDER BY partition_id
    """

    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (CONSUMER_NAME, TOPIC))
            rows = cur.fetchall()

    if not rows:
        return "earliest"

    offsets = {str(partition_id): int(next_offset) for partition_id, next_offset in rows}
    return json.dumps({TOPIC: offsets}, separators=(",", ":"))


def save_offsets(offset_rows: List[Dict[str, int]]) -> None:
    if not offset_rows:
        return

    query = """
    INSERT INTO kafka_offsets (
        consumer_name,
        topic_name,
        partition_id,
        next_offset,
        updated_at
    )
    VALUES (%s, %s, %s, %s, NOW())
    ON CONFLICT (consumer_name, topic_name, partition_id)
    DO UPDATE SET
        next_offset = EXCLUDED.next_offset,
        updated_at = NOW()
    """

    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            for row in offset_rows:
                cur.execute(
                    query,
                    (
                        CONSUMER_NAME,
                        TOPIC,
                        int(row["partition"]),
                        int(row["next_offset"]),
                    ),
                )
        conn.commit()


def upsert_into_vk_posts(rows: List[Tuple[Any, ...]]) -> None:
    if not rows:
        return

    query = """
    INSERT INTO vk_posts (
        user_id,
        owner_id,
        post_id,
        etl_run_id,
        text,
        published_at,
        likes_count,
        comments_count,
        reposts_count,
        views_count,
        raw_json,
        loaded_at
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
    ON CONFLICT (user_id, owner_id, post_id)
    DO UPDATE SET
        etl_run_id = EXCLUDED.etl_run_id,
        text = EXCLUDED.text,
        published_at = EXCLUDED.published_at,
        likes_count = EXCLUDED.likes_count,
        comments_count = EXCLUDED.comments_count,
        reposts_count = EXCLUDED.reposts_count,
        views_count = EXCLUDED.views_count,
        raw_json = EXCLUDED.raw_json,
        loaded_at = NOW()
    """

    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(query, rows)
        conn.commit()


def build_business_rows(result_rows: List[Any]) -> List[Tuple[Any, ...]]:
    rows: List[Tuple[Any, ...]] = []

    for row in result_rows:
        raw_message = json.loads(row["raw_message"])
        raw_post = raw_message.get("post", {})

        rows.append(
            (
                int(row["user_id"]),
                int(row["owner_id"]),
                int(row["post_id"]),
                int(row["etl_run_id"]) if row["etl_run_id"] is not None else None,
                row["text"] or "",
                int(row["published_at"]) if row["published_at"] is not None else None,
                int(row["likes_count"]) if row["likes_count"] is not None else 0,
                int(row["comments_count"]) if row["comments_count"] is not None else 0,
                int(row["reposts_count"]) if row["reposts_count"] is not None else 0,
                int(row["views_count"]) if row["views_count"] is not None else 0,
                Json(raw_post),
            )
        )

    return rows


def load_run_ids_file(path: Optional[str]) -> Dict[str, Any]:
    if not path:
        return {
            "created_run_ids": [],
            "published_run_ids": [],
            "published_counts": {},
            "failed_run_ids": [],
        }

    file_path = Path(path)
    if not file_path.exists():
        raise RuntimeError(f"Run ids file does not exist: {path}")

    return json.loads(file_path.read_text(encoding="utf-8"))


def get_target_run_ids(etl_run_id: Optional[int], run_ids_file: Optional[str]) -> List[int]:
    if etl_run_id is not None:
        return [int(etl_run_id)]

    payload = load_run_ids_file(run_ids_file)
    return [int(run_id) for run_id in payload.get("published_run_ids", [])]


def mark_targets_failed(
    etl_run_id: Optional[int],
    run_ids_file: Optional[str],
    error_message: str,
) -> None:
    target_run_ids = get_target_run_ids(etl_run_id, run_ids_file)
    for run_id in target_run_ids:
        update_etl_run_status(
            run_id,
            "failed",
            error_message=error_message,
            mark_finished=True,
        )


def mark_targets_success(
    etl_run_id: Optional[int],
    run_ids_file: Optional[str],
    counts_by_run_id: Counter,
    default_total_posts: int,
) -> None:
    target_run_ids = get_target_run_ids(etl_run_id, run_ids_file)

    if etl_run_id is not None:
        update_etl_run_status(
            int(etl_run_id),
            "success",
            total_posts=default_total_posts,
            error_message="",
            mark_finished=True,
        )
        return

    for run_id in target_run_ids:
        update_etl_run_status(
            run_id,
            "success",
            total_posts=int(counts_by_run_id.get(int(run_id), 0)),
            error_message="",
            mark_finished=True,
        )


def run(etl_run_id: Optional[int], run_ids_file: Optional[str]) -> None:
    ensure_metadata_tables()

    target_run_ids = get_target_run_ids(etl_run_id, run_ids_file)
    print(f"[INFO] Target EtlRun ids for Spark: {target_run_ids}", file=sys.stderr)

    spark_app_suffix = etl_run_id if etl_run_id is not None else "scheduled"
    spark = (
        SparkSession.builder
        .appName(f"vk-posts-batch-{spark_app_suffix}")
        .getOrCreate()
    )

    try:
        starting_offsets = load_saved_offsets()
        print(f"[INFO] startingOffsets={starting_offsets}", file=sys.stderr)

        kafka_df = (
            spark.read
            .format("kafka")
            .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP_SERVERS)
            .option("subscribe", TOPIC)
            .option("startingOffsets", starting_offsets)
            .option("endingOffsets", "latest")
            .load()
        )

        if kafka_df.rdd.isEmpty():
            print("[INFO] No new Kafka messages found", file=sys.stderr)
            mark_targets_success(
                etl_run_id=etl_run_id,
                run_ids_file=run_ids_file,
                counts_by_run_id=Counter(),
                default_total_posts=0,
            )
            return

        schema = StructType([
            StructField("etl_run_id", LongType(), True),
            StructField("user_id", LongType(), True),
            StructField("owner_id", LongType(), True),
            StructField("post_id", LongType(), True),
            StructField("published_at", LongType(), True),
            StructField("post", StructType([
                StructField("text", StringType(), True),
                StructField("likes", StructType([
                    StructField("count", LongType(), True),
                ]), True),
                StructField("comments", StructType([
                    StructField("count", LongType(), True),
                ]), True),
                StructField("reposts", StructType([
                    StructField("count", LongType(), True),
                ]), True),
                StructField("views", StructType([
                    StructField("count", LongType(), True),
                ]), True),
            ]), True),
        ])

        parsed_df = (
            kafka_df
            .select(
                col("partition"),
                col("offset"),
                col("value").cast("string").alias("raw_message"),
                from_json(col("value").cast("string"), schema).alias("data"),
            )
            .select(
                col("partition"),
                col("offset"),
                col("raw_message"),
                col("data.*"),
            )
        )

        result_df = (
            parsed_df
            .select(
                col("partition"),
                col("offset"),
                col("raw_message"),
                col("etl_run_id"),
                col("user_id"),
                col("owner_id"),
                col("post_id"),
                col("post.text").alias("text"),
                col("published_at"),
                col("post.likes.count").alias("likes_count"),
                col("post.comments.count").alias("comments_count"),
                col("post.reposts.count").alias("reposts_count"),
                col("post.views.count").alias("views_count"),
            )
            .where(
                col("etl_run_id").isin(*target_run_ids)
                & col("user_id").isNotNull()
                & col("owner_id").isNotNull()
                & col("post_id").isNotNull()
            )
            .dropDuplicates(["user_id", "owner_id", "post_id"])
        )

        collected_rows = result_df.collect()
        business_rows = build_business_rows(collected_rows)

        upsert_into_vk_posts(business_rows)
        print(f"[INFO] Upserted rows into vk_posts: {len(business_rows)}", file=sys.stderr)

        counts_by_run_id: Counter = Counter(
            int(row["etl_run_id"])
            for row in collected_rows
            if row["etl_run_id"] is not None
        )

        offsets_df = (
            kafka_df
            .groupBy("partition")
            .agg((spark_max("offset") + 1).alias("next_offset"))
        )

        offset_rows = [
            {
                "partition": int(row["partition"]),
                "next_offset": int(row["next_offset"]),
            }
            for row in offsets_df.collect()
        ]

        save_offsets(offset_rows)
        print(f"[INFO] Saved offsets: {offset_rows}", file=sys.stderr)

        mark_targets_success(
            etl_run_id=etl_run_id,
            run_ids_file=run_ids_file,
            counts_by_run_id=counts_by_run_id,
            default_total_posts=len(business_rows),
        )

    finally:
        spark.stop()


def main() -> None:
    args = parse_args()

    try:
        run(etl_run_id=args.etl_run_id, run_ids_file=args.run_ids_file)
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        try:
            mark_targets_failed(
                etl_run_id=args.etl_run_id,
                run_ids_file=args.run_ids_file,
                error_message=str(exc),
            )
        finally:
            raise


if __name__ == "__main__":
    main()
