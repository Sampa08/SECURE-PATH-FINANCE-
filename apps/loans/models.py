from decimal import Decimal
from django.db import models
from django.conf import settings
from django.utils import timezone


def _application_id_path(instance, filename):
    """Retained so historical migration 0003 can still be loaded."""
    return f"applications/loan_{instance.pk}/{filename}"


# ---------------------------------------------------------------------------
# Loan Product (configured by admin)
# ---------------------------------------------------------------------------

class LoanProduct(models.Model):
    name = models.CharField(max_length=100)
    min_amount = models.DecimalField(max_digits=12, decimal_places=2, default=500)
    max_amount = models.DecimalField(max_digits=12, decimal_places=2, default=50000)
    min_period_months = models.PositiveIntegerField(default=1)
    max_period_months = models.PositiveIntegerField(default=24)
    interest_rate_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("5.00"),
        help_text="Monthly interest rate as a percentage, e.g. 5.00 = 5%"
    )
    loan_to_value_ratio = models.DecimalField(
        max_digits=4, decimal_places=2, default=Decimal("0.70"),
        help_text="Maximum loan as a fraction of collateral value, e.g. 0.70 = 70%"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Loan Product"

    def __str__(self):
        return self.name


# ---------------------------------------------------------------------------
# Loan Application
# ---------------------------------------------------------------------------

class LoanApplication(models.Model):
    # Status choices — enforced by service layer
    APPLIED     = "applied"
    APPROVED    = "approved"
    DISBURSED   = "disbursed"
    REPAYING    = "repaying"
    CLOSED      = "closed"
    DEFAULTED   = "defaulted"
    REJECTED    = "rejected"

    STATUS_CHOICES = [
        (APPLIED,    "Applied"),
        (APPROVED,   "Approved"),
        (DISBURSED,  "Disbursed"),
        (REPAYING,   "Repaying"),
        (CLOSED,     "Closed"),
        (DEFAULTED,  "Defaulted"),
        (REJECTED,   "Rejected"),
    ]

    # Borrower-friendly labels
    BORROWER_STATUS_LABELS = {
        APPLIED:    "Under Review",
        APPROVED:   "Approved",
        DISBURSED:  "Disbursed",
        REPAYING:   "Active Loan",
        CLOSED:     "Closed",
        DEFAULTED:  "Defaulted",
        REJECTED:   "Declined",
    }

    BORROWER_STATUS_COLOURS = {
        APPLIED:    "secondary",
        APPROVED:   "success",
        DISBURSED:  "success",
        REPAYING:   "success",
        CLOSED:     "dark",
        DEFAULTED:  "danger",
        REJECTED:   "danger",
    }

    # Status colour map for officer templates
    STATUS_COLOURS = {
        APPLIED:    "secondary",
        APPROVED:   "success",
        DISBURSED:  "success",
        REPAYING:   "success",
        CLOSED:     "dark",
        DEFAULTED:  "danger",
        REJECTED:   "danger",
    }

    borrower = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="loan_applications"
    )
    product = models.ForeignKey(
        LoanProduct, on_delete=models.PROTECT,
        related_name="applications", null=True, blank=True
    )
    requested_amount = models.DecimalField(max_digits=12, decimal_places=2)
    requested_period_months = models.PositiveIntegerField()
    purpose = models.TextField(blank=True, help_text="What the loan will be used for")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=APPLIED)
    rejection_reason = models.TextField(blank=True)
    approved_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    approved_period_weeks = models.PositiveIntegerField(null=True, blank=True)
    interest_rate_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    total_repayable = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    employment_status = models.CharField(max_length=30, blank=True)
    monthly_income = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    alternative_phone = models.CharField(max_length=20, blank=True)
    reference_phone = models.CharField(max_length=20, blank=True)
    reference_name = models.CharField(max_length=150, blank=True)

    # Employer / organisation details
    employer_name        = models.CharField(max_length=200, blank=True)
    employer_address     = models.TextField(blank=True)
    employer_hr_name     = models.CharField(max_length=150, blank=True)
    employer_hr_phone    = models.CharField(max_length=20, blank=True)
    employer_hr_email    = models.EmailField(blank=True)
    employee_number      = models.CharField(max_length=50, blank=True)
    salary_slip          = models.FileField(upload_to="salary_slips/", null=True, blank=True)
    employer_verified    = models.BooleanField(default=False)
    employer_verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="employment_verifications"
    )
    employer_verified_at = models.DateTimeField(null=True, blank=True)

    loan_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="assigned_applications"
    )

    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-applied_at"]
        verbose_name = "Loan Application"

    def __str__(self):
        return f"Loan #{self.pk} — {self.borrower} — {self.get_status_display()}"

    @property
    def status_colour(self):
        return self.STATUS_COLOURS.get(self.status, "secondary")

    @property
    def borrower_status_label(self):
        return self.BORROWER_STATUS_LABELS.get(self.status, self.get_status_display())

    @property
    def borrower_status_colour(self):
        return self.BORROWER_STATUS_COLOURS.get(self.status, "secondary")

    @property
    def collateral(self):
        return getattr(self, "_collateral_cache", None) or \
               self.collateral_items.first()


# ---------------------------------------------------------------------------
# Loan Offer
# ---------------------------------------------------------------------------

class LoanOffer(models.Model):
    PENDING  = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    RESPONSE_CHOICES = [
        (PENDING,  "Pending"),
        (ACCEPTED, "Accepted"),
        (DECLINED, "Declined"),
    ]

    application = models.OneToOneField(
        LoanApplication, on_delete=models.CASCADE, related_name="offer"
    )
    offered_amount = models.DecimalField(max_digits=12, decimal_places=2)
    interest_rate_percent = models.DecimalField(max_digits=5, decimal_places=2)
    period_months = models.PositiveIntegerField()
    monthly_payment = models.DecimalField(max_digits=12, decimal_places=2)
    total_repayable = models.DecimalField(max_digits=12, decimal_places=2)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="created_offers"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    borrower_response = models.CharField(
        max_length=10, choices=RESPONSE_CHOICES, default=PENDING
    )
    responded_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name = "Loan Offer"

    def __str__(self):
        return f"Offer for Loan #{self.application_id} — ZMW {self.offered_amount}"


# ---------------------------------------------------------------------------
# Loan Agreement
# ---------------------------------------------------------------------------

class LoanAgreement(models.Model):
    application = models.OneToOneField(
        LoanApplication, on_delete=models.CASCADE, related_name="agreement"
    )
    agreement_pdf = models.FileField(
        upload_to="agreements/", null=True, blank=True
    )
    signed_at = models.DateTimeField(null=True, blank=True)
    signed_by_borrower = models.BooleanField(default=False)
    witnessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="witnessed_agreements"
    )

    class Meta:
        verbose_name = "Loan Agreement"

    def __str__(self):
        return f"Agreement for Loan #{self.application_id}"
