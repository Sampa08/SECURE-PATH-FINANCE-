from decimal import Decimal
from django import forms
from .models import LoanApplication, LoanProduct, LoanOffer
from apps.collateral.models import CollateralItem


class MultipleFileInput(forms.FileInput):
    """FileInput that allows selecting multiple files.

    Django < 5.0 has no built-in multiple-file widget, and ClearableFileInput
    explicitly rejects the ``multiple`` attribute.
    """

    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    """FileField that accepts several uploaded files and returns a list.

    Django < 5.0 has no built-in multiple-file field, and the default
    ``FileField`` cannot handle the list produced by ``MultipleFileInput``.
    """

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            return [single_file_clean(f, initial) for f in data]
        return [single_file_clean(data, initial)]


class LoanApplicationForm(forms.Form):
    """Single-page loan application form for borrowers."""

    # --- Loan details ---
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

    requested_amount = forms.DecimalField(
        label="How much do you need? (ZMW)",
        min_value=Decimal("200"),
        max_value=Decimal("500000"),
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            "class": "form-control form-control-lg",
            "placeholder": "e.g. 5000",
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
            "placeholder": "e.g. Business stock purchase, school fees, medical expenses...",
        }),
    )

    # --- Borrower financial info ---
    EMPLOYMENT_CHOICES = [
        ("", "— Select —"),
        ("employed", "Employed (salaried)"),
        ("self_employed", "Self-employed / Business owner"),
        ("informal", "Informal / casual work"),
        ("unemployed", "Unemployed"),
        ("other", "Other"),
    ]
    employment_status = forms.ChoiceField(
        label="Employment status",
        choices=EMPLOYMENT_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    monthly_income = forms.DecimalField(
        label="Estimated monthly income (ZMW)",
        min_value=Decimal("0"),
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 3500",
            "step": "100",
        }),
    )
    contact_phone = forms.CharField(
        label="Contact phone number",
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 0971234567",
        }),
    )

    # --- Employer / Organisation ---
    employer_name = forms.CharField(
        label="Employer / organisation name",
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. Zambia National Commercial Bank",
        }),
    )
    employer_address = forms.CharField(
        label="Employer address",
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 2,
            "placeholder": "e.g. Cairo Road, Lusaka",
        }),
    )
    employer_hr_name = forms.CharField(
        label="HR contact full name",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. Mrs. Chanda Mwale",
        }),
    )
    employer_hr_phone = forms.CharField(
        label="HR contact phone",
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 0966123456",
        }),
    )
    employer_hr_email = forms.EmailField(
        label="HR contact email",
        required=False,
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. hr@company.zm",
        }),
    )
    employee_number = forms.CharField(
        label="Employee / payroll number",
        max_length=50,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. EMP-00123",
        }),
    )

    # --- Collateral (only required when requested_amount > 500) ---
    collateral_category = forms.ChoiceField(
        label="Type of collateral",
        required=False,
        choices=[("", "— Select —")] + list(CollateralItem.CATEGORY_CHOICES),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    collateral_description = forms.CharField(
        label="Describe the item",
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
            "placeholder": (
                "Include make, model, colour, serial number and condition.\n"
                "e.g. Samsung 55-inch 4K Smart TV, model UA55AU7000, black, working, purchased 2022"
            ),
        }),
    )
    estimated_value = forms.DecimalField(
        label="Your estimated value (ZMW)",
        min_value=Decimal("1"),
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 8000",
            "step": "100",
        }),
    )
    proof_of_ownership = forms.FileField(
        label="Proof of ownership",
        required=False,
        widget=forms.FileInput(attrs={
            "class": "form-control",
            "accept": "image/*,.pdf",
        }),
        help_text="Logbook, title deed, receipt, or valuation certificate. PDF or image, max 10 MB.",
    )
    video = forms.FileField(
        label="Video of Collateral",
        required=False,
        widget=forms.FileInput(attrs={
            "class": "form-control",
            "accept": "video/*",
        }),
        help_text="Short video showing the item from all angles. Max 50 MB.",
    )

    # Single multi-image upload field (front, back, sides — min 3)
    photos = MultipleFileField(
        label="Photos of Collateral",
        required=False,
        widget=MultipleFileInput(attrs={
            "class": "form-control",
            "accept": "image/*",
            "id": "id_photos",
        }),
        help_text="Minimum 3 photos (front, back and sides); more are welcome, up to 4. Hold Ctrl/Cmd to select multiple.",
    )

    # --- Delivery ---
    DELIVERY_CHOICES = [
        ("yango_self", "I will arrange and pay for delivery myself"),
        ("yango_spf",  "I need Secure Path Finance to arrange and pay for delivery"),
    ]
    delivery_method = forms.ChoiceField(
        label="How will you deliver the collateral to us?",
        required=False,
        choices=DELIVERY_CHOICES,
        initial="yango_self",
        widget=forms.RadioSelect(),
    )

    agree_to_terms = forms.BooleanField(
        required=True,
        label="I agree to the loan agreement",
        error_messages={"required": "You must read and agree to the loan agreement before submitting."},
    )

    # Threshold above which collateral is required
    COLLATERAL_THRESHOLD = Decimal("500")

    def clean(self):
        cleaned = super().clean()
        amount = cleaned.get("requested_amount")

        if amount and amount > self.COLLATERAL_THRESHOLD:
            if not cleaned.get("collateral_category"):
                self.add_error("collateral_category", "Asset category is required for loans over ZMW 500.")
            if not cleaned.get("collateral_description"):
                self.add_error("collateral_description", "Asset description is required for loans over ZMW 500.")
            if not cleaned.get("estimated_value"):
                self.add_error("estimated_value", "Estimated value is required for loans over ZMW 500.")

        return cleaned

    def clean_photos(self):
        # Django's FileField only captures one file when multiple=True.
        # Validation against the 3-photo minimum is enforced in the view
        # (which has access to request.FILES.getlist). Here we just pass through.
        return self.cleaned_data.get("photos")

    def _check_size(self, f, max_mb=5):
        if f and hasattr(f, "size") and f.size > max_mb * 1024 * 1024:
            raise forms.ValidationError(f"File must be under {max_mb} MB.")
        return f

    def clean_proof_of_ownership(self):
        return self._check_size(self.cleaned_data.get("proof_of_ownership"), max_mb=10)

    def clean_video(self):
        return self._check_size(self.cleaned_data.get("video"), max_mb=50)


class CollateralForm(forms.ModelForm):
    class Meta:
        model = CollateralItem
        fields = [
            "category", "description", "estimated_value_zmw",
            "photo_1", "photo_2", "photo_3", "photo_4",
            "proof_of_ownership_doc",
        ]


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
        widget=forms.NumberInput(attrs={"class": "form-control",
                                        "placeholder": "e.g. 5000"}),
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


class InspectionForm(forms.Form):
    """Loan officer records the physical inspection."""
    appraised_value_zmw = forms.DecimalField(
        label="Appraised Value (ZMW)",
        min_value=Decimal("1"),
        decimal_places=2,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "100"}),
    )
    condition = forms.ChoiceField(
        label="Condition",
        choices=[("", "— Select —"),
                 ("excellent", "Excellent"), ("good", "Good"),
                 ("fair", "Fair"), ("poor", "Poor")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    handover_date = forms.DateField(
        label="Handover Date",
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    notes = forms.CharField(
        label="Inspection Notes",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )


class LoanOfferForm(forms.Form):
    """Loan officer creates an offer after inspection."""
    offered_amount = forms.DecimalField(
        label="Offer Amount (ZMW)",
        min_value=Decimal("1"),
        decimal_places=2,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "100"}),
    )
    PERIOD_CHOICES = [
        ("1", "1 Week — 15%"),
        ("2", "2 Weeks — 20%"),
        ("3", "3 Weeks — 25%"),
        ("4", "4 Weeks — 30%"),
    ]
    period_months = forms.ChoiceField(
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
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.5"}),
        help_text="Auto-set by period. Override if needed.",
    )
    notes = forms.CharField(
        label="Notes for Borrower",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )


class RejectionForm(forms.Form):
    REASON_CHOICES = [
        ("", "— Select a reason —"),
        ("insufficient_collateral", "Collateral value is insufficient"),
        ("poor_collateral_condition", "Collateral is in poor condition"),
        ("unverifiable_collateral", "Collateral ownership cannot be verified"),
        ("low_income", "Insufficient or unverifiable income"),
        ("high_risk", "Application assessed as high risk"),
        ("incomplete_documents", "Required documents are missing or incomplete"),
        ("existing_debt", "Applicant has existing unpaid obligations"),
        ("identity_mismatch", "Identity verification failed"),
        ("other", "Other (see notes below)"),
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
