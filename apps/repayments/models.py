import os
from django.db import models
from django.conf import settings


def _payment_proof_path(instance, filename):
    return f"proof_of_payment/user_{instance.application.borrower_id}/{filename}"


class RepaymentSchedule(models.Model):
    """
    One schedule per disbursed loan application.
    Generated automatically when the loan is marked Disbursed.
    """
    application = models.OneToOneField(
        "loans.LoanApplication",
        on_delete=models.CASCADE,
        related_name="repayment_schedule",
    )
    generated_at = models.DateTimeField(auto_now_add=True)
    total_installments = models.PositiveIntegerField()

    class Meta:
        verbose_name = "Repayment Schedule"

    def __str__(self):
        return f"Schedule for Loan #{self.application_id}"

    @property
    def paid_count(self):
        return self.installments.filter(status=Installment.PAID).count()

    @property
    def overdue_count(self):
        return self.installments.filter(status=Installment.OVERDUE).count()

    @property
    def total_paid(self):
        from django.db.models import Sum
        return self.installments.filter(
            status=Installment.PAID
        ).aggregate(t=Sum("total_due_zmw"))["t"] or 0

    @property
    def total_outstanding(self):
        from django.db.models import Sum
        return self.installments.exclude(
            status__in=[Installment.PAID, Installment.WAIVED]
        ).aggregate(t=Sum("total_due_zmw"))["t"] or 0


class Installment(models.Model):
    PENDING = "pending"
    PAID    = "paid"
    OVERDUE = "overdue"
    WAIVED  = "waived"

    STATUS_CHOICES = [
        (PENDING, "Pending"),
        (PAID,    "Paid"),
        (OVERDUE, "Overdue"),
        (WAIVED,  "Waived"),
    ]

    STATUS_COLOURS = {
        PENDING: "secondary",
        PAID:    "success",
        OVERDUE: "danger",
        WAIVED:  "info",
    }

    schedule = models.ForeignKey(
        RepaymentSchedule, on_delete=models.CASCADE, related_name="installments"
    )
    installment_number = models.PositiveIntegerField()
    due_date = models.DateField()
    principal_zmw = models.DecimalField(max_digits=12, decimal_places=2)
    interest_zmw  = models.DecimalField(max_digits=12, decimal_places=2)
    total_due_zmw = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)

    class Meta:
        ordering = ["installment_number"]

    def __str__(self):
        return f"Installment #{self.installment_number} — Loan #{self.schedule.application_id}"

    @property
    def status_colour(self):
        return self.STATUS_COLOURS.get(self.status, "secondary")


class Payment(models.Model):
    MOBILE_MONEY   = "mobile_money"
    BANK_TRANSFER  = "bank_transfer"
    CASH           = "cash"

    METHOD_CHOICES = [
        (MOBILE_MONEY,  "Mobile Money"),
        (BANK_TRANSFER, "Bank Transfer"),
        (CASH,          "Cash"),
    ]

    application = models.ForeignKey(
        "loans.LoanApplication",
        on_delete=models.CASCADE,
        related_name="payments",
    )
    installment = models.ForeignKey(
        Installment, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="payments"
    )
    amount_zmw = models.DecimalField(max_digits=12, decimal_places=2)
    payment_date = models.DateField()
    payment_method = models.CharField(max_length=20, choices=METHOD_CHOICES)
    reference_number = models.CharField(max_length=100, blank=True)
    proof_of_payment = models.FileField(
        upload_to=_payment_proof_path, null=True, blank=True
    )
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="recorded_payments",
    )
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-payment_date"]

    def __str__(self):
        return f"Payment ZMW {self.amount_zmw} — Loan #{self.application_id}"
