import os
import random
import string
from datetime import timedelta

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone
from django.conf import settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _nrc_upload_path(instance, filename):
    return f"nrc/user_{instance.user_id}/{filename}"


def _generate_otp():
    length = getattr(settings, "OTP_LENGTH", 6)
    return "".join(random.choices(string.digits, k=length))


# ---------------------------------------------------------------------------
# User Manager
# ---------------------------------------------------------------------------

class UserManager(BaseUserManager):
    def create_user(self, phone=None, password=None, **extra):
        user = self.model(phone=phone or "", **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email=None, password=None, phone=None, **extra):
        extra.setdefault("role", "admin")
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        if email:
            extra["email"] = email.lower().strip()
        return self.create_user(phone=phone, password=password, **extra)


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------

class User(AbstractBaseUser, PermissionsMixin):
    BORROWER = "borrower"
    STAFF    = "staff"
    ADMIN    = "admin"
    MANAGER  = "manager"
    ROLE_CHOICES = [
        (BORROWER, "Borrower"),
        (STAFF,    "Loan Officer / Staff"),
        (ADMIN,    "Admin"),
        (MANAGER,  "Manager"),
    ]

    phone = models.CharField(max_length=20, unique=True, blank=True, null=True)
    email = models.EmailField(unique=True, blank=True, null=True)
    full_name = models.CharField(max_length=150)
    nrc_number = models.CharField(max_length=30, blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=BORROWER)

    is_phone_verified = models.BooleanField(default=False)
    is_nrc_verified = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        verbose_name = "User"
        verbose_name_plural = "Users"

    def __str__(self):
        return f"{self.full_name} ({self.phone})"

    @property
    def is_borrower(self):
        return self.role == self.BORROWER

    @property
    def is_loan_officer(self):
        return self.role in (self.STAFF, self.ADMIN, self.MANAGER)

    @property
    def is_manager(self):
        return self.role == self.MANAGER


# ---------------------------------------------------------------------------
# OTP Code
# ---------------------------------------------------------------------------

class OTPCode(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="otp_codes"
    )
    code = models.CharField(max_length=10, default=_generate_otp)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.pk:
            expiry = getattr(settings, "OTP_EXPIRY_MINUTES", 10)
            self.expires_at = timezone.now() + timedelta(minutes=expiry)
        super().save(*args, **kwargs)

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def is_valid(self):
        return not self.is_used and not self.is_expired

    def __str__(self):
        return f"OTP {self.code} for {self.user.phone} (valid={self.is_valid})"


# ---------------------------------------------------------------------------
# NRC Document
# ---------------------------------------------------------------------------

class NRCDocument(models.Model):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    STATUS_CHOICES = [
        (PENDING, "Pending Review"),
        (APPROVED, "Approved"),
        (REJECTED, "Rejected"),
    ]

    FRONT = "front"
    BACK = "back"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="nrc_document",
    )
    front_image = models.ImageField(upload_to=_nrc_upload_path)
    back_image = models.ImageField(upload_to=_nrc_upload_path)
    selfie_image = models.ImageField(
        upload_to=_nrc_upload_path, null=True, blank=True,
        help_text="Photo of the borrower's face, captured at sign-up",
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=PENDING)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="nrc_verifications",
    )
    rejection_reason = models.TextField(blank=True)

    class Meta:
        verbose_name = "NRC Document"

    def __str__(self):
        return f"NRC — {self.user} [{self.status}]"
