from __future__ import annotations

import json
from typing import Any, Dict, Iterable

from kafka import KafkaProducer


def create_producer(bootstrap_servers: str) -> KafkaProducer:
    return KafkaProducer(
        bootstrap_servers=bootstrap_servers,
        value_serializer=lambda value: json.dumps(
            value,
            ensure_ascii=False,
        ).encode("utf-8"),
    )


def publish_posts(
    producer: KafkaProducer,
    topic: str,
    posts: Iterable[Dict[str, Any]],
) -> int:
    sent_count = 0

    for post in posts:
        producer.send(topic, post)
        sent_count += 1

    producer.flush()
    return sent_count