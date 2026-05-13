from django.conf import settings
from django.db import models


class EtlRun(models.Model):
    class Status(models.TextChoices):
        CREATED = "created"
        RUNNING = "running"
        SUCCESS = "success"
        FAILED = "failed"

    class RunType(models.TextChoices):
        MANUAL = "manual"
        SCHEDULED = "scheduled"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.CREATED,
    )
    run_type = models.CharField(
        max_length=20,
        choices=RunType.choices,
        default=RunType.MANUAL,
    )
    airflow_dag_run_id = models.CharField(max_length=255, blank=True)
    total_posts = models.IntegerField(default=0)
    error_message = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)