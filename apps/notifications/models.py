from django.db import models
from django.conf import settings


class Notification(models.Model):
    LOAN_APPLIED   = "loan_applied"
    LOAN_APPROVED  = "loan_approved"
    LOAN_REJECTED  = "loan_rejected"
    LOAN_DISBURSED = "loan_disbursed"
    LOAN_ELIGIBLE  = "loan_eligible"
    GENERAL        = "general"

    TYPE_CHOICES = [
        (LOAN_APPLIED,   "Loan Application Received"),
        (LOAN_APPROVED,  "Loan Approved"),
        (LOAN_REJECTED,  "Loan Rejected"),
        (LOAN_DISBURSED, "Loan Disbursed"),
        (LOAN_ELIGIBLE,  "Eligible for New Loan"),
        (GENERAL,        "General"),
    ]

    TYPE_ICONS = {
        LOAN_APPLIED:   "bi-file-earmark-check",
        LOAN_APPROVED:  "bi-check-circle-fill",
        LOAN_REJECTED:  "bi-x-circle-fill",
        LOAN_DISBURSED: "bi-cash-stack",
        LOAN_ELIGIBLE:  "bi-star-fill",
        GENERAL:        "bi-bell-fill",
    }

    TYPE_COLOURS = {
        LOAN_APPLIED:   "primary",
        LOAN_APPROVED:  "success",
        LOAN_REJECTED:  "danger",
        LOAN_DISBURSED: "success",
        LOAN_ELIGIBLE:  "warning",
        GENERAL:        "secondary",
    }

    user       = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    type       = models.CharField(max_length=30, choices=TYPE_CHOICES, default=GENERAL)
    title      = models.CharField(max_length=120)
    body       = models.TextField()
    is_read    = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Notification"

    def __str__(self):
        return f"{self.title} → {self.user}"

    @property
    def icon(self):
        return self.TYPE_ICONS.get(self.type, "bi-bell-fill")

    @property
    def colour(self):
        return self.TYPE_COLOURS.get(self.type, "secondary")
