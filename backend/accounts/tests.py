from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient


class RegisterApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_register_creates_user_with_hashed_password(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "unit_user",
                "email": "unit@example.com",
                "password": "password123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(username="unit_user")
        self.assertEqual(user.email, "unit@example.com")
        self.assertTrue(user.check_password("password123"))
        self.assertNotEqual(user.password, "password123")
        self.assertNotIn("password", response.data)

    def test_register_rejects_short_password(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "short_password_user",
                "email": "short@example.com",
                "password": "123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(User.objects.filter(username="short_password_user").exists())

    def test_register_rejects_duplicate_username(self):
        User.objects.create_user(username="duplicate", password="password123")

        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "duplicate",
                "email": "duplicate@example.com",
                "password": "password123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(User.objects.filter(username="duplicate").count(), 1)
