from django.conf import settings
from django.db import models


class VkPost(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    owner_id = models.BigIntegerField()
    post_id = models.BigIntegerField()
    etl_run_id = models.BigIntegerField(null=True, blank=True)

    text = models.TextField(blank=True)
    published_at = models.BigIntegerField(null=True, blank=True)

    likes_count = models.BigIntegerField(default=0)
    comments_count = models.BigIntegerField(default=0)
    reposts_count = models.BigIntegerField(default=0)
    views_count = models.BigIntegerField(default=0)

    raw_json = models.JSONField(null=True, blank=True)

    loaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "vk_posts"
        unique_together = ("user", "owner_id", "post_id")
        ordering = ("-published_at", "-id")