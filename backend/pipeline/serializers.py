from rest_framework import serializers

from .models import EtlRun


class EtlRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = EtlRun
        fields = (
            "id",
            "status",
            "run_type",
            "airflow_dag_run_id",
            "total_posts",
            "error_message",
            "started_at",
            "finished_at",
            "created_at",
        )
        read_only_fields = fields