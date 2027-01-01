from decimal import Decimal
import re
from django import forms
from .models import LoanApplication, LoanProduct, LoanOffer


def validate_phone(value, field_name="Phone number"):
    """Ensure the number is exactly 10 digits (optionally starting with +260)."""
    if not value:
        return value
    # Strip spaces and dashes
    cleaned = value.strip().replace(" ", "").replace("-", "")
    # Allow +260XXXXXXXXX (13 chars) or 0XXXXXXXXX (10 digits)
    if cleaned.startswith("+260"):
        digits = cleaned[4:]
    elif cleaned.startswith("260"):
        digits = cleaned[3:]
    else:
        digits = cleaned
    if not digits.isdigit() or len(digits) != 9:
        # Also accept plain 10-digit starting with 0
        if cleaned.startswith("0") and cleaned.isdigit() and len(cleaned) == 10:
            return cleaned
        raise forms.ValidationError(
            f"{field_name} must be 10 digits (e.g. 0971234567)."
        )
    return cleaned


# ---------------------------------------------------------------------------
# Loan Application Form — salary-based, no collateral
# ---------------------------------------------------------------------------

class LoanApplicationForm(forms.Form):
    """Salary-based loan application form."""

    # Tiered loan limits based on repayment history
    # New borrower: ZMW 200 — 500
    # 1 paid loan:  ZMW 200 — 2,000
    # 3+ paid loans: ZMW 200 — 10,000
    # These are enforced in the view based on borrower history.

    PERIOD_CHOICES = [
        ("1", "1 Week — 15% interest"),
        ("2", "2 Weeks — 20% interest"),
        ("3", "3 Weeks — 25% interest"),
        ("4", "4 Weeks — 30% interest"),
    ]
    PERIOD_RATES = {
        "1": 15,
        "2": 20,
        "3": 25,
        "4": 30,
    }

    # --- Loan details ---
    requested_amount = forms.DecimalField(
        label="How much do you need? (ZMW)",
        min_value=Decimal("200"),
        max_value=Decimal("50000"),
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            "class": "form-control form-control-lg",
            "placeholder": "e.g. 1000",
            "step": "100",
            "id": "id_requested_amount",
        }),
    )
    requested_period_months = forms.ChoiceField(
        label="Repayment Period",
        choices=PERIOD_CHOICES,
        initial="1",
        widget=forms.RadioSelect(attrs={"class": "period-radio"}),
    )
    purpose = forms.CharField(
        label="What will you use the loan for?",
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 2,
            "placeholder": "e.g. School fees, medical expenses, business stock...",
        }),
    )

    # --- Employer / Organisation (required) ---
    employer_name = forms.CharField(
        label="Employer / organisation name",
        max_length=200,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. Zambia National Commercial Bank",
        }),
    )
    employee_number = forms.CharField(
        label="Employee / payroll number",
        max_length=50,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. EMP-00123",
        }),
    )
    monthly_income = forms.DecimalField(
        label="Monthly salary (ZMW)",
        min_value=Decimal("1"),
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 5000",
            "step": "100",
        }),
    )
    contact_phone = forms.CharField(
        label="Your contact phone number",
        max_length=20,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 0971234567",
        }),
    )
    alternative_phone = forms.CharField(
        label="Alternative phone number",
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 0961234567",
        }),
    )
    reference_phone = forms.CharField(
        label="Reference phone number",
        max_length=20,
        help_text="A person we can contact if we cannot reach you.",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 0951234567",
        }),
    )
    reference_name = forms.CharField(
        label="Reference full name",
        max_length=150,
        help_text="Full name of the reference person.",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. John Banda",
        }),
    )
    employer_address = forms.CharField(
        label="Employer address",
        required=True,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. Cairo Road, Lusaka",
        }),
    )
    employer_hr_name = forms.CharField(
        label="HR contact full name",
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. Mrs. Chanda Mwale",
        }),
    )
    employer_hr_phone = forms.CharField(
        label="HR contact phone",
        max_length=20,
        required=True,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 0966123456",
        }),
    )
    employer_hr_email = forms.EmailField(
        label="HR contact email",
        required=True,
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. hr@company.zm",
        }),
    )

    # --- Salary slip upload ---
    salary_slip = forms.FileField(
        label="Latest salary slip",
        required=False,
        widget=forms.FileInput(attrs={
            "class": "form-control",
            "accept": "image/*,.pdf",
        }),
        help_text="Upload your most recent payslip. PDF or image, max 5 MB.",
    )

    # --- Agreement ---
    agree_to_terms = forms.BooleanField(
        required=True,
        label="I agree to the loan agreement",
        error_messages={"required": "You must read and agree to the loan agreement before submitting."},
    )

    def clean(self):
        cleaned = super().clean()
        amount  = cleaned.get("requested_amount")
        income  = cleaned.get("monthly_income")

        # Credit limit check — max 50% of monthly salary
        if amount and income and income > 0:
            max_allowed = income * Decimal("0.5")
            if amount > max_allowed:
                self.add_error(
                    "requested_amount",
                    f"The maximum loan you can apply for is 50% of your monthly salary "
                    f"(ZMW {max_allowed:,.2f}). Please reduce your requested amount."
                )
        return cleaned

    def clean_contact_phone(self):
        return validate_phone(self.cleaned_data.get("contact_phone"), "Contact phone")

    def clean_alternative_phone(self):
        val = self.cleaned_data.get("alternative_phone")
        if val:
            return validate_phone(val, "Alternative phone")
        return val

    def clean_reference_phone(self):
        return validate_phone(self.cleaned_data.get("reference_phone"), "Reference phone")

    def clean_employer_hr_phone(self):
        val = self.cleaned_data.get("employer_hr_phone")
        if val:
            return validate_phone(val, "HR contact phone")
        return val

    def _check_size(self, f, max_mb=5):
        if f and hasattr(f, "size") and f.size > max_mb * 1024 * 1024:
            raise forms.ValidationError(f"File must be under {max_mb} MB.")
        return f

    def clean_salary_slip(self):
        return self._check_size(self.cleaned_data.get("salary_slip"), max_mb=5)


# ---------------------------------------------------------------------------
# Officer forms
# ---------------------------------------------------------------------------

class ApprovalForm(forms.Form):
    """Loan officer approves an application with the agreed terms."""
    PERIOD_CHOICES = [
        ("1", "1 Week — 15% interest"),
        ("2", "2 Weeks — 20% interest"),
        ("3", "3 Weeks — 25% interest"),
        ("4", "4 Weeks — 30% interest"),
    ]

    approved_amount = forms.DecimalField(
        label="Approved Amount (ZMW)",
        min_value=Decimal("1"),
        decimal_places=2,
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "e.g. 1000"}),
    )
    period_weeks = forms.ChoiceField(
        label="Repayment Period",
        choices=PERIOD_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    interest_rate_percent = forms.DecimalField(
        label="Interest Rate (%)",
        min_value=Decimal("0.1"),
        max_value=Decimal("100"),
        decimal_places=2,
        initial=Decimal("15.00"),
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Auto-filled based on period. Override only if needed.",
    )
    notes = forms.CharField(
        label="Notes to borrower (optional)",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2,
                                     "placeholder": "Any extra detail for the borrower..."}),
    )


class RejectionForm(forms.Form):
    REASON_CHOICES = [
        ("", "— Select a reason —"),
        ("low_income",           "Insufficient or unverifiable income"),
        ("employer_unverified",  "Employment could not be verified"),
        ("high_risk",            "Application assessed as high risk"),
        ("incomplete_documents", "Required documents are missing or incomplete"),
        ("existing_debt",        "Applicant has existing unpaid obligations"),
        ("identity_mismatch",    "Identity verification failed"),
        ("exceeds_credit_limit", "Requested amount exceeds credit limit"),
        ("other",                "Other (see notes below)"),
    ]

    reason = forms.ChoiceField(
        label="Rejection Reason",
        choices=REASON_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    notes = forms.CharField(
        label="Additional notes to borrower (optional)",
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control", "rows": 3,
            "placeholder": "Any extra detail you want the borrower to know...",
        }),
    )
