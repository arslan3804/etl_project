from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

from db_utils import get_pg_connection


API_URL = "https://api.vk.ru/method/wall.get"
API_VERSION = "5.199"
PAGE_SIZE = 100


class VKApiError(Exception):
    pass


@dataclass
class SyncState:
    owner_id: int
    last_seen_post_id: Optional[int] = None
    last_run_at: Optional[datetime] = None
    initial_load_completed: bool = False


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_owner_ids(raw: Optional[str]) -> List[int]:
    """
    Оставлено для обратной совместимости со старыми тестами/ручным запуском.
    Новый producer больше не читает VK_OWNER_IDS из .env.
    """
    if not raw:
        return []

    owner_ids: List[int] = []
    for item in raw.split(","):
        value = item.strip()
        if not value:
            continue
        owner_ids.append(int(value))

    return owner_ids


def get_community_id(user_id: int, owner_id: int) -> int:
    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id
                FROM vk_sources_vkcommunity
                WHERE user_id = %s
                  AND owner_id = %s
                """,
                (user_id, owner_id),
            )
            row = cur.fetchone()

    if row is None:
        raise RuntimeError(
            f"VkCommunity was not found for user_id={user_id}, owner_id={owner_id}"
        )

    return int(row[0])


def load_state(user_id: int, owner_id: int) -> SyncState:
    community_id = get_community_id(user_id, owner_id)

    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT last_seen_post_id, last_run_at, initial_load_completed
                FROM vk_sources_vksyncstate
                WHERE user_id = %s
                  AND community_id = %s
                """,
                (user_id, community_id),
            )
            row = cur.fetchone()

    if row is None:
        return SyncState(owner_id=owner_id)

    return SyncState(
        owner_id=owner_id,
        last_seen_post_id=int(row[0]) if row[0] is not None else None,
        last_run_at=row[1],
        initial_load_completed=bool(row[2]),
    )


def save_state(user_id: int, owner_id: int, state: SyncState) -> None:
    community_id = get_community_id(user_id, owner_id)

    with get_pg_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO vk_sources_vksyncstate (
                    user_id,
                    community_id,
                    last_seen_post_id,
                    initial_load_completed,
                    last_run_at
                )
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (user_id, community_id)
                DO UPDATE SET
                    last_seen_post_id = EXCLUDED.last_seen_post_id,
                    initial_load_completed = EXCLUDED.initial_load_completed,
                    last_run_at = EXCLUDED.last_run_at
                """,
                (
                    user_id,
                    community_id,
                    state.last_seen_post_id,
                    state.initial_load_completed,
                    state.last_run_at,
                ),
            )
        conn.commit()


def vk_api_call(
    access_token: str,
    owner_id: int,
    offset: int,
    count: int = PAGE_SIZE,
    filter_value: str = "owner",
    max_retries: int = 5,
    timeout: int = 30,
) -> Dict[str, Any]:
    params = {
        "owner_id": owner_id,
        "count": count,
        "offset": offset,
        "filter": filter_value,
        "v": API_VERSION,
        "access_token": access_token,
    }

    last_error: Optional[Exception] = None

    for attempt in range(1, max_retries + 1):
        try:
            response = requests.get(API_URL, params=params, timeout=timeout)
            response.raise_for_status()
            payload = response.json()

            if "error" in payload:
                error = payload["error"]
                error_code = error.get("error_code")
                error_msg = error.get("error_msg", "Unknown VK API error")

                if error_code in {6, 9, 10, 29} and attempt < max_retries:
                    sleep_s = min(2 ** attempt, 20)
                    time.sleep(sleep_s)
                    continue

                raise VKApiError(f"VK API error {error_code}: {error_msg}")

            if "response" not in payload:
                raise VKApiError(f"Unexpected VK response: {payload}")

            return payload["response"]

        except (requests.RequestException, ValueError, VKApiError) as exc:
            last_error = exc
            if attempt == max_retries:
                break
            sleep_s = min(2 ** attempt, 20)
            time.sleep(sleep_s)

    raise VKApiError(f"Request failed after {max_retries} attempts: {last_error}")


def fetch_page(access_token: str, owner_id: int, offset: int) -> Tuple[int, List[Dict[str, Any]]]:
    response = vk_api_call(
        access_token=access_token,
        owner_id=owner_id,
        offset=offset,
        count=PAGE_SIZE,
        filter_value="owner",
    )

    total_count = int(response.get("count", 0))
    items = response.get("items", [])
    return total_count, items


def fetch_all_posts(access_token: str, owner_id: int) -> List[Dict[str, Any]]:
    all_posts: List[Dict[str, Any]] = []
    offset = 0
    total_count_reported: Optional[int] = None

    while True:
        total_count, items = fetch_page(access_token, owner_id, offset)

        if total_count_reported is None:
            total_count_reported = total_count
            print(
                f"[INFO] Total posts reported by VK API for owner_id={owner_id}: {total_count_reported}",
                file=sys.stderr,
            )

        if not items:
            break

        all_posts.extend(items)
        offset += len(items)

        print(
            f"[INFO] Loaded page: owner_id={owner_id}, "
            f"offset={offset - len(items)}, received={len(items)}, "
            f"total_loaded={len(all_posts)}",
            file=sys.stderr,
        )

        if len(items) < PAGE_SIZE:
            break

    return all_posts


def fetch_only_new_posts(
    access_token: str,
    owner_id: int,
    last_seen_post_id: int,
) -> List[Dict[str, Any]]:
    new_posts: List[Dict[str, Any]] = []
    offset = 0

    while True:
        _, items = fetch_page(access_token, owner_id, offset)

        if not items:
            break

        page_new_count = 0
        stop_reached = False

        for post in items:
            post_id = int(post["id"])

            if post_id <= last_seen_post_id:
                stop_reached = True
                break

            new_posts.append(post)
            page_new_count += 1

        print(
            f"[INFO] Loaded page: owner_id={owner_id}, offset={offset}, "
            f"received={len(items)}, fresh={page_new_count}",
            file=sys.stderr,
        )

        if stop_reached:
            break

        if len(items) < PAGE_SIZE:
            break

        offset += len(items)

    return new_posts


def reverse_posts_for_output(posts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    posts.reverse()
    return posts


def get_max_post_id(posts: List[Dict[str, Any]]) -> Optional[int]:
    if not posts:
        return None
    return max(int(post["id"]) for post in posts)


def collect_new_posts_for_owner(
    access_token: str,
    owner_id: int,
    user_id: int,
    etl_run_id: int,
) -> List[Dict[str, Any]]:
    print("=" * 80, file=sys.stderr)
    print(
        f"[INFO] Starting sync for user_id={user_id}, "
        f"owner_id={owner_id}, etl_run_id={etl_run_id}",
        file=sys.stderr,
    )

    state = load_state(user_id=user_id, owner_id=owner_id)

    if not state.initial_load_completed or state.last_seen_post_id is None:
        print("[INFO] Initial load mode: fetching all posts", file=sys.stderr)
        posts = fetch_all_posts(access_token, owner_id)
    else:
        print(
            f"[INFO] Incremental mode: last_seen_post_id={state.last_seen_post_id}",
            file=sys.stderr,
        )
        posts = fetch_only_new_posts(access_token, owner_id, state.last_seen_post_id)

    posts = reverse_posts_for_output(posts)

    wrapped_posts: List[Dict[str, Any]] = []
    for post in posts:
        wrapped_posts.append(
            {
                "etl_run_id": etl_run_id,
                "user_id": user_id,
                "owner_id": owner_id,
                "post_id": int(post["id"]),
                "published_at": int(post.get("date", 0)),
                "post": post,
            }
        )

    new_max_post_id = get_max_post_id(posts)
    if new_max_post_id is not None:
        if state.last_seen_post_id is None:
            state.last_seen_post_id = new_max_post_id
        else:
            state.last_seen_post_id = max(state.last_seen_post_id, new_max_post_id)

    state.initial_load_completed = True
    state.last_run_at = utc_now()
    save_state(user_id=user_id, owner_id=owner_id, state=state)

    print(
        f"[INFO] Sync finished for user_id={user_id}, owner_id={owner_id}. "
        f"Collected {len(wrapped_posts)} posts. "
        f"last_seen_post_id={state.last_seen_post_id}",
        file=sys.stderr,
    )

    return wrapped_posts


def collect_new_posts(
    access_token: str,
    owner_ids: List[int],
    user_id: int,
    etl_run_id: int,
) -> List[Dict[str, Any]]:
    all_posts: List[Dict[str, Any]] = []

    print(
        f"[INFO] Starting sync for user_id={user_id}, "
        f"communities={len(owner_ids)}, etl_run_id={etl_run_id}",
        file=sys.stderr,
    )

    for owner_id in owner_ids:
        owner_posts = collect_new_posts_for_owner(
            access_token=access_token,
            owner_id=owner_id,
            user_id=user_id,
            etl_run_id=etl_run_id,
        )
        all_posts.extend(owner_posts)

    return all_posts
