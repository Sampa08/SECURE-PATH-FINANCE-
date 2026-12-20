from django.db import models
from django.conf import settings


class AuditLog(models.Model):
    """
    Immutable record of every significant action in the system.
    Written by apps.audit.utils.log_action(); never edited after creation.
    """

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100)          # e.g. 'loan.approved'
    target_model = models.CharField(max_length=100, blank=True)
    target_id = models.CharField(max_length=50, blank=True)
    before_state = models.JSONField(null=True, blank=True)
    after_state = models.JSONField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    extra = models.JSONField(null=True, blank=True)    # any extra context
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-timestamp"]
        verbose_name = "Audit Log Entry"
        verbose_name_plural = "Audit Log Entries"

    def __str__(self):
        actor = self.actor_id or "anonymous"
        return f"[{self.timestamp:%Y-%m-%d %H:%M}] {actor} → {self.action}"
