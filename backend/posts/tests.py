from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from .models import VkPost


class PostsApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user1 = User.objects.create_user(username="posts_user1", password="password123")
        self.user2 = User.objects.create_user(username="posts_user2", password="password123")

        VkPost.objects.create(
            user=self.user1,
            owner_id=-237493777,
            post_id=101,
            etl_run_id=1,
            text="post user1 community1",
            published_at=1710000000,
            likes_count=1,
            comments_count=2,
            reposts_count=3,
            views_count=4,
            raw_json={"id": 101, "text": "post user1 community1"},
        )
        VkPost.objects.create(
            user=self.user1,
            owner_id=-219637541,
            post_id=102,
            etl_run_id=1,
            text="post user1 community2",
            published_at=1710000100,
            raw_json={"id": 102},
        )
        VkPost.objects.create(
            user=self.user2,
            owner_id=-159869884,
            post_id=201,
            etl_run_id=2,
            text="post user2",
            published_at=1710000200,
            raw_json={"id": 201},
        )

    def test_posts_endpoint_requires_authentication(self):
        response = self.client.get("/api/posts/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_sees_only_own_posts(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get("/api/posts/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        post_ids = {item["post_id"] for item in response.data}
        self.assertEqual(post_ids, {101, 102})

    def test_owner_id_filter(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get("/api/posts/?owner_id=-237493777")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["post_id"], 101)
        self.assertEqual(response.data[0]["owner_id"], -237493777)

    def test_same_post_id_can_exist_for_different_users_but_isolated_in_api(self):
        VkPost.objects.create(
            user=self.user2,
            owner_id=-237493777,
            post_id=101,
            text="same external post for user2",
            published_at=1710000300,
            raw_json={"id": 101},
        )
        self.client.force_authenticate(user=self.user2)

        response = self.client.get("/api/posts/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        matching = [item for item in response.data if item["post_id"] == 101]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["text"], "same external post for user2")
