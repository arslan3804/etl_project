from rest_framework import serializers

from .models import VkPost


class VkPostSerializer(serializers.ModelSerializer):
    class Meta:
        model = VkPost
        fields = (
            "id",
            "owner_id",
            "post_id",
            "etl_run_id",
            "text",
            "published_at",
            "likes_count",
            "comments_count",
            "reposts_count",
            "views_count",
            "raw_json",
            "loaded_at",
        )