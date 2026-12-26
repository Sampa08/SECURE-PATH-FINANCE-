from decimal import Decimal
from django.db import models
from django.conf import settings
from django.utils import timezone


class Expense(models.Model):
    CATEGORY_CHOICES = [
        ("rent",        "Rent / Office"),
        ("salaries",    "Salaries"),
        ("transport",   "Transport"),
        ("utilities",   "Utilities"),
        ("marketing",   "Marketing"),
        ("equipment",   "Equipment"),
        ("legal",       "Legal & Compliance"),
        ("other",       "Other"),
    ]

    description  = models.CharField(max_length=255)
    category     = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default="other")
    amount       = models.DecimalField(max_digits=12, decimal_places=2)
    date         = models.DateField(default=timezone.now)
    recorded_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="expenses_recorded",
    )
    notes        = models.TextField(blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name = "Expense"

    def __str__(self):
        return f"{self.description} — ZMW {self.amount} ({self.date})"
