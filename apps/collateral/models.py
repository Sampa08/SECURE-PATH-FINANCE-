import os
from django.db import models
from django.conf import settings


def _collateral_photo_path(instance, filename):
    return f"collateral_photos/loan_{instance.application_id}/{filename}"


def _collateral_video_path(instance, filename):
    return f"collateral_videos/loan_{instance.application_id}/{filename}"


def _ownership_doc_path(instance, filename):
    return f"proof_of_ownership/loan_{instance.application_id}/{filename}"


def _inspection_report_path(instance, filename):
    return f"inspection_reports/loan_{instance.collateral.application_id}/{filename}"


# ---------------------------------------------------------------------------
# Collateral Item
# ---------------------------------------------------------------------------

class CollateralItem(models.Model):
    ELECTRONICS = "electronics"
    VEHICLE     = "vehicle"
    PROPERTY    = "property"
    JEWELLERY   = "jewellery"
    OTHER       = "other"

    CATEGORY_CHOICES = [
        (ELECTRONICS, "Electronics"),
        (VEHICLE,     "Vehicle"),
        (PROPERTY,    "Property / Land"),
        (JEWELLERY,   "Jewellery / Valuables"),
        (OTHER,       "Other"),
    ]

    # Custody type — determined at inspection
    PHYSICAL  = "physical"   # item stored at our office
    DOCUMENTS = "documents"  # ownership docs held, item stays with borrower

    CUSTODY_CHOICES = [
        (PHYSICAL,  "Physical item stored at our office"),
        (DOCUMENTS, "Ownership documents held — item with borrower"),
    ]

    application = models.ForeignKey(
        "loans.LoanApplication",
        on_delete=models.CASCADE,
        related_name="collateral_items"
    )
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    description = models.TextField(help_text="Detailed description of the item")
    estimated_value_zmw = models.DecimalField(
        max_digits=12, decimal_places=2,
        help_text="Borrower's estimated value in ZMW"
    )

    # Photos (up to 4)
    photo_1 = models.ImageField(upload_to=_collateral_photo_path, null=True, blank=True)
    photo_2 = models.ImageField(upload_to=_collateral_photo_path, null=True, blank=True)
    photo_3 = models.ImageField(upload_to=_collateral_photo_path, null=True, blank=True)
    photo_4 = models.ImageField(upload_to=_collateral_photo_path, null=True, blank=True)

    proof_of_ownership_doc = models.FileField(
        upload_to=_ownership_doc_path, null=True, blank=True,
        help_text="Logbook, title deed, receipt, etc."
    )

    # Video
    video = models.FileField(
        upload_to=_collateral_video_path, null=True, blank=True,
        help_text="Short video of the collateral item (max 50 MB)"
    )

    # Yango delivery
    DELIVERY_SELF       = "self"
    DELIVERY_YANGO_SELF = "yango_self"
    DELIVERY_YANGO_SPF  = "yango_spf"
    DELIVERY_PERSONAL   = "personal"

    DELIVERY_CHOICES = [
        (DELIVERY_PERSONAL,   "I will bring it to your office personally"),
        (DELIVERY_YANGO_SELF, "I will send it via Yango (I pay the fare)"),
        (DELIVERY_YANGO_SPF,  "I will send it via Yango (Secure Path Finance pays the fare)"),
    ]

    delivery_method = models.CharField(
        max_length=20,
        choices=DELIVERY_CHOICES,
        blank=True,
        default="",
    )
    yango_delivery_cost_zmw = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Filled in by admin if SPF paid for Yango — added to loan total"
    )

    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Collateral Item"

    def __str__(self):
        return f"{self.get_category_display()} — Loan #{self.application_id}"

    @property
    def photos(self):
        return [p for p in [self.photo_1, self.photo_2, self.photo_3, self.photo_4] if p]


# ---------------------------------------------------------------------------
# Collateral Inspection
# ---------------------------------------------------------------------------

class CollateralInspection(models.Model):
    EXCELLENT = "excellent"
    GOOD      = "good"
    FAIR      = "fair"
    POOR      = "poor"

    CONDITION_CHOICES = [
        (EXCELLENT, "Excellent"),
        (GOOD,      "Good"),
        (FAIR,      "Fair"),
        (POOR,      "Poor"),
    ]

    collateral = models.OneToOneField(
        CollateralItem, on_delete=models.CASCADE, related_name="inspection"
    )
    inspector = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="inspections_done"
    )
    inspected_at = models.DateTimeField(default=None, null=True, blank=True)
    appraised_value_zmw = models.DecimalField(max_digits=12, decimal_places=2)
    condition = models.CharField(max_length=20, choices=CONDITION_CHOICES)
    custody_type = models.CharField(
        max_length=20,
        choices=CollateralItem.CUSTODY_CHOICES,
        default=CollateralItem.PHYSICAL
    )
    storage_location = models.CharField(
        max_length=255,
        help_text="Where the item or documents are stored"
    )
    handover_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    inspection_report = models.FileField(
        upload_to=_inspection_report_path, null=True, blank=True
    )

    class Meta:
        verbose_name = "Collateral Inspection"

    def __str__(self):
        return f"Inspection — {self.collateral}"


# ---------------------------------------------------------------------------
# Collateral Release
# ---------------------------------------------------------------------------

class CollateralRelease(models.Model):
    LOAN_CLOSED  = "loan_closed"
    DEFAULTED    = "loan_defaulted"
    REJECTED     = "application_rejected"

    REASON_CHOICES = [
        (LOAN_CLOSED, "Loan Closed — Repaid in Full"),
        (DEFAULTED,   "Loan Defaulted — Collateral Recovered"),
        (REJECTED,    "Application Rejected"),
    ]

    collateral = models.OneToOneField(
        CollateralItem, on_delete=models.CASCADE, related_name="release"
    )
    released_at = models.DateTimeField(auto_now_add=True)
    released_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, related_name="collateral_releases"
    )
    reason = models.CharField(max_length=30, choices=REASON_CHOICES)
    receipt_pdf = models.FileField(upload_to="release_receipts/", null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name = "Collateral Release"

    def __str__(self):
        return f"Release — {self.collateral} [{self.get_reason_display()}]"
