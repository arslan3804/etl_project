from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from vk_sources.models import VkCommunity, VkCredential

from .models import EtlRun
from .serializers import EtlRunSerializer
from .services import trigger_airflow_dag


class StartEtlRunView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        has_token = VkCredential.objects.filter(user=request.user).exists()
        if not has_token:
            return Response(
                {"detail": "Сначала сохраните VK-токен."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        has_active_communities = VkCommunity.objects.filter(
            user=request.user,
            is_active=True,
        ).exists()

        if not has_active_communities:
            return Response(
                {"detail": "Добавьте хотя бы одно активное сообщество VK."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        run = EtlRun.objects.create(
            user=request.user,
            status=EtlRun.Status.CREATED,
            run_type=EtlRun.RunType.MANUAL,
        )

        try:
            dag_run_id = trigger_airflow_dag(run.id)
        except Exception as exc:
            run.status = EtlRun.Status.FAILED
            run.error_message = str(exc)
            run.finished_at = timezone.now()
            run.save(
                update_fields=[
                    "status",
                    "error_message",
                    "finished_at",
                ]
            )

            return Response(
                {
                    "id": run.id,
                    "status": run.status,
                    "error_message": run.error_message,
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        run.airflow_dag_run_id = dag_run_id
        run.status = EtlRun.Status.RUNNING
        run.started_at = timezone.now()
        run.save(
            update_fields=[
                "airflow_dag_run_id",
                "status",
                "started_at",
            ]
        )

        return Response(EtlRunSerializer(run).data)


class EtlRunListView(generics.ListAPIView):
    serializer_class = EtlRunSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return EtlRun.objects.filter(
            user=self.request.user,
        ).order_by("-created_at")


class EtlRunDetailView(generics.RetrieveAPIView):
    serializer_class = EtlRunSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return EtlRun.objects.filter(user=self.request.user)