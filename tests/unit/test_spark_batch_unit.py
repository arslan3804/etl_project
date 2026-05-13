import importlib
import json

import pytest


@pytest.fixture(scope="module")
def batch_module():
    pytest.importorskip("pyspark")
    return importlib.import_module("spark_jobs.vk_posts_batch")


def test_build_business_rows_maps_nested_vk_json_to_flat_tuple(batch_module):
    raw_message = {
        "etl_run_id": 15,
        "user_id": 3,
        "owner_id": -237493777,
        "post_id": 777,
        "published_at": 1710000000,
        "post": {
            "id": 777,
            "text": "test post",
            "likes": {"count": 11},
            "comments": {"count": 2},
            "reposts": {"count": 1},
            "views": {"count": 100},
        },
    }
    result_rows = [
        {
            "raw_message": json.dumps(raw_message, ensure_ascii=False),
            "etl_run_id": 15,
            "user_id": 3,
            "owner_id": -237493777,
            "post_id": 777,
            "text": "test post",
            "published_at": 1710000000,
            "likes_count": 11,
            "comments_count": 2,
            "reposts_count": 1,
            "views_count": 100,
        }
    ]

    rows = batch_module.build_business_rows(result_rows)

    assert len(rows) == 1
    assert rows[0][:10] == (
        3,
        -237493777,
        777,
        15,
        "test post",
        1710000000,
        11,
        2,
        1,
        100,
    )


def test_get_target_run_ids_for_manual_mode(batch_module):
    assert batch_module.get_target_run_ids(etl_run_id=123, run_ids_file=None) == [123]


def test_get_target_run_ids_for_scheduled_mode(tmp_path, batch_module):
    path = tmp_path / "run_ids.json"
    path.write_text(
        json.dumps({"published_run_ids": [10, 11], "created_run_ids": [9, 10, 11]}),
        encoding="utf-8",
    )

    assert batch_module.get_target_run_ids(etl_run_id=None, run_ids_file=str(path)) == [10, 11]
