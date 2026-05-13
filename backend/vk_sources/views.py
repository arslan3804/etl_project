from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .crypto import encrypt_token
from .models import VkCommunity, VkCredential
from .serializers import (
    VkCommunitySerializer,
    VkTokenSerializer,
    VkTokenStatusSerializer,
)


class VkTokenView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        credential = VkCredential.objects.filter(user=request.user).first()

        if credential is None:
            return Response(
                {
                    "has_token": False,
                    "created_at": None,
                    "updated_at": None,
                }
            )

        serializer = VkTokenStatusSerializer(credential)
        return Response(serializer.data)

    def post(self, request):
        return self._save_token(request)

    def put(self, request):
        return self._save_token(request)

    def _save_token(self, request):
        serializer = VkTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        token = serializer.validated_data["token"]
        encrypted_token = encrypt_token(token)

        credential, _ = VkCredential.objects.update_or_create(
            user=request.user,
            defaults={
                "encrypted_token": encrypted_token,
            },
        )

        response_serializer = VkTokenStatusSerializer(credential)
        return Response(response_serializer.data)


class VkCommunityListCreateView(generics.ListCreateAPIView):
    serializer_class = VkCommunitySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return VkCommunity.objects.filter(
            user=self.request.user,
        ).order_by("owner_id")

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["request"] = self.request
        return context


class VkCommunityDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = VkCommunitySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return VkCommunity.objects.filter(user=self.request.user)