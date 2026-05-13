from django.urls import path

from .views import EtlRunDetailView, EtlRunListView, StartEtlRunView

urlpatterns = [
    path("runs/start/", StartEtlRunView.as_view(), name="etl-run-start"),
    path("runs/", EtlRunListView.as_view(), name="etl-run-list"),
    path("runs/<int:pk>/", EtlRunDetailView.as_view(), name="etl-run-detail"),
]