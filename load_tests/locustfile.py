import os
import random
import uuid

from locust import HttpUser, between, task

TEST_COMMUNITIES = [
    int(value.strip())
    for value in os.getenv(
        "TEST_COMMUNITIES",
        "-237493777,-219637541,-159869884,-214025063",
    ).split(",")
    if value.strip()
]
VK_TOKEN = os.getenv("VK_TOKEN", "")
ENABLE_ETL_START = os.getenv("ENABLE_ETL_START", "false").lower() == "true"


class EtlWebUser(HttpUser):
    """
    Нагрузочный профиль для проверки Django API.
    По умолчанию НЕ запускает ETL, чтобы случайно не создать много Airflow DAG Run.
    Для проверки ручного запуска ETL отдельно можно выставить ENABLE_ETL_START=true,
    но лучше использовать очень малое число пользователей: -u 1 или -u 2.
    """

    wait_time = between(1, 3)

    def on_start(self):
        suffix = uuid.uuid4().hex[:10]
        self.username = f"load_{suffix}"
        self.password = "password123"
        self.access = None

        self.client.post(
            "/api/auth/register/",
            json={
                "username": self.username,
                "email": f"{self.username}@example.com",
                "password": self.password,
            },
            name="POST /api/auth/register/",
        )

        token_response = self.client.post(
            "/api/token/",
            json={"username": self.username, "password": self.password},
            name="POST /api/token/",
        )
        if token_response.status_code == 200:
            self.access = token_response.json().get("access")

        if not self.access:
            return

        self.headers = {"Authorization": f"Bearer {self.access}"}

        if VK_TOKEN:
            self.client.put(
                "/api/vk/token/",
                headers=self.headers,
                json={"token": VK_TOKEN},
                name="PUT /api/vk/token/",
            )

        for owner_id in random.sample(TEST_COMMUNITIES, k=min(2, len(TEST_COMMUNITIES))):
            self.client.post(
                "/api/vk/communities/",
                headers=self.headers,
                json={"owner_id": owner_id, "name": f"Load {owner_id}", "is_active": True},
                name="POST /api/vk/communities/",
            )

    @task(4)
    def get_posts(self):
        if self.access:
            self.client.get("/api/posts/", headers=self.headers, name="GET /api/posts/")

    @task(3)
    def get_communities(self):
        if self.access:
            self.client.get("/api/vk/communities/", headers=self.headers, name="GET /api/vk/communities/")

    @task(3)
    def get_runs(self):
        if self.access:
            self.client.get("/api/pipeline/runs/", headers=self.headers, name="GET /api/pipeline/runs/")

    @task(1)
    def get_token_status(self):
        if self.access:
            self.client.get("/api/vk/token/", headers=self.headers, name="GET /api/vk/token/")

    @task(1)
    def maybe_start_etl(self):
        if self.access and ENABLE_ETL_START:
            self.client.post(
                "/api/pipeline/runs/start/",
                headers=self.headers,
                name="POST /api/pipeline/runs/start/",
            )
