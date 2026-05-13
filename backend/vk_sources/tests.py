import os

from cryptography.fernet import Fernet
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from .crypto import decrypt_token
from .models import VkCommunity, VkCredential


class VkSourcesApiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        os.environ.setdefault("APP_FERNET_KEY", Fernet.generate_key().decode())

    def setUp(self):
        self.client = APIClient()
        self.user1 = User.objects.create_user(username="user1", password="password123")
        self.user2 = User.objects.create_user(username="user2", password="password123")

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def test_token_endpoint_requires_authentication(self):
        response = self.client.get("/api/vk/token/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_get_token_status_when_token_absent(self):
        self.authenticate(self.user1)

        response = self.client.get("/api/vk/token/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["has_token"], False)
        self.assertIsNone(response.data["created_at"])
        self.assertIsNone(response.data["updated_at"])

    def test_put_token_encrypts_value_and_never_returns_token(self):
        self.authenticate(self.user1)
        plain_token = "vk_test_token"

        response = self.client.put(
            "/api/vk/token/",
            {"token": plain_token},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["has_token"], True)
        self.assertNotIn("token", response.data)

        credential = VkCredential.objects.get(user=self.user1)
        self.assertNotEqual(credential.encrypted_token, plain_token)
        self.assertEqual(decrypt_token(credential.encrypted_token), plain_token)

    def test_empty_token_is_rejected(self):
        self.authenticate(self.user1)

        response = self.client.put(
            "/api/vk/token/",
            {"token": ""},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(VkCredential.objects.filter(user=self.user1).exists())

    def test_create_community(self):
        self.authenticate(self.user1)

        response = self.client.post(
            "/api/vk/communities/",
            {"owner_id": -237493777, "name": "Test community", "is_active": True},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        community = VkCommunity.objects.get(user=self.user1, owner_id=-237493777)
        self.assertEqual(community.name, "Test community")
        self.assertTrue(community.is_active)

    def test_owner_id_zero_is_rejected(self):
        self.authenticate(self.user1)

        response = self.client.post(
            "/api/vk/communities/",
            {"owner_id": 0, "name": "Invalid", "is_active": True},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_community_list_is_isolated_by_user(self):
        VkCommunity.objects.create(user=self.user1, owner_id=-1, name="u1")
        VkCommunity.objects.create(user=self.user2, owner_id=-2, name="u2")
        self.authenticate(self.user1)

        response = self.client.get("/api/vk/communities/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        owner_ids = [item["owner_id"] for item in response.data]
        self.assertEqual(owner_ids, [-1])

    def test_user_cannot_access_another_user_community_detail(self):
        other_community = VkCommunity.objects.create(user=self.user2, owner_id=-999, name="other")
        self.authenticate(self.user1)

        response = self.client.get(f"/api/vk/communities/{other_community.id}/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
