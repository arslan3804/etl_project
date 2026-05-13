from django.urls import path

from .views import (
    VkCommunityDetailView,
    VkCommunityListCreateView,
    VkTokenView,
)

urlpatterns = [
    path("token/", VkTokenView.as_view(), name="vk-token"),
    path("communities/", VkCommunityListCreateView.as_view(), name="vk-community-list"),
    path("communities/<int:pk>/", VkCommunityDetailView.as_view(), name="vk-community-detail"),
]