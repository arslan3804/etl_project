from django.urls import path

from .views import VkPostListView

urlpatterns = [
    path("", VkPostListView.as_view(), name="vk-post-list"),
]