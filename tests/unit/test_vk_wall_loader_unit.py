from datetime import datetime, timezone

import pytest

from src import vk_wall_loader as loader
from src.vk_wall_loader import SyncState


def test_parse_owner_ids_handles_empty_value():
    assert loader.parse_owner_ids(None) == []
    assert loader.parse_owner_ids("") == []


def test_parse_owner_ids_parses_comma_separated_values():
    assert loader.parse_owner_ids("-237493777, -219637541") == [-237493777, -219637541]


def test_parse_owner_ids_raises_for_invalid_value():
    with pytest.raises(ValueError):
        loader.parse_owner_ids("-1, invalid")


def test_get_max_post_id_returns_maximum_id():
    assert loader.get_max_post_id([{"id": 10}, {"id": 5}, {"id": 99}]) == 99


def test_get_max_post_id_returns_none_for_empty_list():
    assert loader.get_max_post_id([]) is None


def test_reverse_posts_for_output_changes_vk_desc_order_to_chronological_order():
    posts = [{"id": 3}, {"id": 2}, {"id": 1}]
    result = loader.reverse_posts_for_output(posts)
    assert [post["id"] for post in result] == [1, 2, 3]


def test_fetch_only_new_posts_stops_after_last_seen_post_id(monkeypatch):
    pages = [
        (5, [{"id": 12}, {"id": 11}, {"id": 10}]),
        (5, [{"id": 9}, {"id": 8}]),
    ]

    def fake_fetch_page(access_token, owner_id, offset):
        return pages.pop(0)

    monkeypatch.setattr(loader, "fetch_page", fake_fetch_page)

    result = loader.fetch_only_new_posts("token", -237493777, last_seen_post_id=10)

    assert [post["id"] for post in result] == [12, 11]


def test_collect_new_posts_for_owner_initial_load_wraps_posts_and_saves_state(monkeypatch):
    saved_states = []
    fake_posts = [
        {"id": 2, "date": 200, "text": "newer"},
        {"id": 1, "date": 100, "text": "older"},
    ]

    monkeypatch.setattr(
        loader,
        "load_state",
        lambda user_id, owner_id: SyncState(owner_id=owner_id),
    )
    monkeypatch.setattr(
        loader,
        "fetch_all_posts",
        lambda access_token, owner_id: list(fake_posts),
    )
    monkeypatch.setattr(
        loader,
        "save_state",
        lambda user_id, owner_id, state: saved_states.append((user_id, owner_id, state)),
    )

    result = loader.collect_new_posts_for_owner(
        access_token="token",
        owner_id=-237493777,
        user_id=7,
        etl_run_id=11,
    )

    assert [row["post_id"] for row in result] == [1, 2]
    assert result[0]["user_id"] == 7
    assert result[0]["etl_run_id"] == 11
    assert result[0]["owner_id"] == -237493777
    assert result[0]["published_at"] == 100
    assert result[0]["post"]["text"] == "older"

    assert len(saved_states) == 1
    saved_user_id, saved_owner_id, saved_state = saved_states[0]
    assert saved_user_id == 7
    assert saved_owner_id == -237493777
    assert saved_state.last_seen_post_id == 2
    assert saved_state.initial_load_completed is True
    assert isinstance(saved_state.last_run_at, datetime)
    assert saved_state.last_run_at.tzinfo is not None


def test_collect_new_posts_for_owner_incremental_load_uses_last_seen(monkeypatch):
    saved_states = []
    state = SyncState(
        owner_id=-219637541,
        last_seen_post_id=100,
        last_run_at=datetime.now(timezone.utc),
        initial_load_completed=True,
    )
    fake_posts = [
        {"id": 102, "date": 300, "text": "fresh 2"},
        {"id": 101, "date": 200, "text": "fresh 1"},
    ]

    monkeypatch.setattr(loader, "load_state", lambda user_id, owner_id: state)
    monkeypatch.setattr(
        loader,
        "fetch_only_new_posts",
        lambda access_token, owner_id, last_seen_post_id: list(fake_posts),
    )
    monkeypatch.setattr(
        loader,
        "save_state",
        lambda user_id, owner_id, state: saved_states.append(state),
    )

    result = loader.collect_new_posts_for_owner(
        access_token="token",
        owner_id=-219637541,
        user_id=8,
        etl_run_id=12,
    )

    assert [row["post_id"] for row in result] == [101, 102]
    assert all(row["user_id"] == 8 for row in result)
    assert all(row["etl_run_id"] == 12 for row in result)
    assert saved_states[0].last_seen_post_id == 102
