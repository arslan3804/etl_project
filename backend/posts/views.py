from rest_framework import generics, permissions

from .models import VkPost
from .serializers import VkPostSerializer


class VkPostListView(generics.ListAPIView):
    serializer_class = VkPostSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = VkPost.objects.filter(user=self.request.user)

        owner_id = self.request.query_params.get("owner_id")
        if owner_id:
            queryset = queryset.filter(owner_id=owner_id)

        return queryset.order_by("-published_at", "-id")