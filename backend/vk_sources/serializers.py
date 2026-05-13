from rest_framework import serializers

from .models import VkCommunity, VkCredential


class VkTokenSerializer(serializers.Serializer):
    token = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
        allow_blank=False,
    )


class VkTokenStatusSerializer(serializers.ModelSerializer):
    has_token = serializers.SerializerMethodField()

    class Meta:
        model = VkCredential
        fields = ("has_token", "created_at", "updated_at")

    def get_has_token(self, obj):
        return bool(obj.encrypted_token)


class VkCommunitySerializer(serializers.ModelSerializer):
    class Meta:
        model = VkCommunity
        fields = (
            "id",
            "owner_id",
            "name",
            "is_active",
            "created_at",
        )
        read_only_fields = (
            "id",
            "created_at",
        )

    def validate_owner_id(self, value):
        if value == 0:
            raise serializers.ValidationError("owner_id не может быть равен 0.")

        return value

    def create(self, validated_data):
        request = self.context["request"]
        user = request.user

        community, _ = VkCommunity.objects.update_or_create(
            user=user,
            owner_id=validated_data["owner_id"],
            defaults={
                "name": validated_data.get("name", ""),
                "is_active": validated_data.get("is_active", True),
            },
        )

        return community