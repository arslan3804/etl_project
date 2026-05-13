import os
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from vk_sources.crypto import encrypt_token
from vk_sources.models import VkCommunity, VkCredential

from .models import EtlRun


class PipelineApiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        os.environ.setdefault("APP_FERNET_KEY", Fernet.generate_key().decode())

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="pipeline_user", password="password123")
        self.client.force_authenticate(user=self.user)

    def test_start_run_requires_vk_token(self):
        response = self.client.post("/api/pipeline/runs/start/", {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("VK-токен", response.data["detail"])
        self.assertEqual(EtlRun.objects.count(), 0)

    def test_start_run_requires_active_community(self):
        VkCredential.objects.create(user=self.user, encrypted_token=encrypt_token("vk_token"))

        response = self.client.post("/api/pipeline/runs/start/", {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("сообщество", response.data["detail"])
        self.assertEqual(EtlRun.objects.count(), 0)

    @patch("pipeline.views.trigger_airflow_dag", return_value="manual_etl_run_1")
    def test_start_run_creates_etl_run_and_triggers_airflow(self, mocked_trigger):
        VkCredential.objects.create(user=self.user, encrypted_token=encrypt_token("vk_token"))
        VkCommunity.objects.create(user=self.user, owner_id=-237493777, is_active=True)

        response = self.client.post("/api/pipeline/runs/start/", {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        run = EtlRun.objects.get(user=self.user)
        self.assertEqual(run.status, EtlRun.Status.RUNNING)
        self.assertEqual(run.run_type, EtlRun.RunType.MANUAL)
        self.assertEqual(run.airflow_dag_run_id, "manual_etl_run_1")
        mocked_trigger.assert_called_once_with(run.id)

    @patch("pipeline.views.trigger_airflow_dag", side_effect=RuntimeError("airflow unavailable"))
    def test_start_run_marks_failed_when_airflow_is_unavailable(self, mocked_trigger):
        VkCredential.objects.create(user=self.user, encrypted_token=encrypt_token("vk_token"))
        VkCommunity.objects.create(user=self.user, owner_id=-237493777, is_active=True)

        response = self.client.post("/api/pipeline/runs/start/", {}, format="json")

        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        run = EtlRun.objects.get(user=self.user)
        self.assertEqual(run.status, EtlRun.Status.FAILED)
        self.assertIn("airflow unavailable", run.error_message)
