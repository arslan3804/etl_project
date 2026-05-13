from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import psycopg2
from cryptography.fernet import Fernet


def get_db_config() -> Dict[str, Any]:
    return {
        "host": os.getenv("DB_HOST", "warehouse-postgres"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", "vk_warehouse"),
        "user": os.getenv("DB_USER", "etl"),
        "password": os.getenv("DB_PASSWORD", "etl"),
    }


def get_pg_connection():
    return psycopg2.connect(**get_db_config())


def decrypt_token(encrypted_token: str) -> str:
    key = os.environ.get("APP_FERNET_KEY")
    if not key:
        raise RuntimeError("APP_FERNET_KEY is not set")

    fernet = Fernet(key.encode("utf-8"))
    return fernet.decrypt(encrypted_token.encode("utf-8")).decode("utf-8")


def load_etl_run_config(etl_run_id: int) -> Dict[str, Any]:
    """
    Загружает настройки конкретного ETL-запуска из таблиц Django.
    Используется ручным запуском: один EtlRun -> один пользователь.
    """
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, user_id, status
                FROM pipeline_etlrun
                WHERE id = %s
                """,
                (etl_run_id,),
            )
            run_row = cur.fetchone()

            if run_row is None:
                raise RuntimeError(f"EtlRun with id={etl_run_id} was not found")

            _, user_id, _ = run_row

            cur.execute(
                """
                SELECT encrypted_token
                FROM vk_sources_vkcredential
                WHERE user_id = %s
                """,
                (user_id,),
            )
            credential_row = cur.fetchone()

            if credential_row is None:
                raise RuntimeError(f"VK token for user_id={user_id} was not found")

            encrypted_token = credential_row[0]

            cur.execute(
                """
                SELECT owner_id
                FROM vk_sources_vkcommunity
                WHERE user_id = %s
                  AND is_active = TRUE
                ORDER BY owner_id
                """,
                (user_id,),
            )
            owner_ids = [int(row[0]) for row in cur.fetchall()]

            if not owner_ids:
                raise RuntimeError(f"No active VK communities for user_id={user_id}")

    return {
        "etl_run_id": int(etl_run_id),
        "user_id": int(user_id),
        "vk_token": decrypt_token(encrypted_token),
        "owner_ids": owner_ids,
    }


def load_scheduled_user_configs() -> List[Dict[str, Any]]:
    """
    Возвращает всех пользователей, которые готовы к плановой загрузке:
    - есть сохранённый VK-токен;
    - есть хотя бы одно активное сообщество.

    Возвращает список конфигураций без etl_run_id. EtlRun создаётся отдельно
    для каждого пользователя в scheduled producer.
    """
    query = """
    SELECT
        u.id AS user_id,
        c.encrypted_token,
        ARRAY_AGG(comm.owner_id ORDER BY comm.owner_id) AS owner_ids
    FROM auth_user u
    JOIN vk_sources_vkcredential c
      ON c.user_id = u.id
    JOIN vk_sources_vkcommunity comm
      ON comm.user_id = u.id
     AND comm.is_active = TRUE
    GROUP BY u.id, c.encrypted_token
    ORDER BY u.id
    """

    configs: List[Dict[str, Any]] = []

    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()

    for user_id, encrypted_token, owner_ids in rows:
        owner_ids_list = [int(owner_id) for owner_id in owner_ids]
        configs.append(
            {
                "user_id": int(user_id),
                "vk_token": decrypt_token(encrypted_token),
                "owner_ids": owner_ids_list,
            }
        )

    return configs


def create_etl_run(user_id: int, run_type: str = "scheduled") -> int:
    """
    Создаёт EtlRun из ETL-кода без импорта Django.
    Для плановой загрузки создаётся отдельный EtlRun на каждого пользователя.
    """
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pipeline_etlrun (
                    user_id,
                    status,
                    run_type,
                    airflow_dag_run_id,
                    total_posts,
                    error_message,
                    started_at,
                    finished_at,
                    created_at
                )
                VALUES (%s, 'running', %s, '', 0, '', NOW(), NULL, NOW())
                RETURNING id
                """,
                (int(user_id), run_type),
            )
            row = cur.fetchone()
        conn.commit()

    if row is None:
        raise RuntimeError(f"Failed to create EtlRun for user_id={user_id}")

    return int(row[0])


def update_etl_run_airflow_dag_run_id(etl_run_id: int, airflow_dag_run_id: str) -> None:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE pipeline_etlrun
                SET airflow_dag_run_id = %s
                WHERE id = %s
                """,
                (airflow_dag_run_id, int(etl_run_id)),
            )
        conn.commit()


def update_etl_run_status(
    etl_run_id: int,
    status: str,
    *,
    total_posts: Optional[int] = None,
    error_message: Optional[str] = None,
    mark_started: bool = False,
    mark_finished: bool = False,
) -> None:
    """
    Обновляет pipeline_etlrun из ETL-скриптов без импорта Django.
    Это нужно, потому что producer и Spark запускаются внутри Airflow.
    """
    assignments: List[str] = ["status = %s"]
    params: List[Any] = [status]

    if total_posts is not None:
        assignments.append("total_posts = %s")
        params.append(int(total_posts))

    if error_message is not None:
        assignments.append("error_message = %s")
        params.append(str(error_message)[:5000])

    if mark_started:
        assignments.append("started_at = COALESCE(started_at, NOW())")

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
