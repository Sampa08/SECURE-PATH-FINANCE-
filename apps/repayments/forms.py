from django import forms
from .models import Payment


class PaymentUploadForm(forms.Form):
    """Borrower uploads proof of payment for an installment."""
    installment_id = forms.IntegerField(widget=forms.HiddenInput())
    amount_zmw = forms.DecimalField(
        label="Amount Paid (ZMW)",
        min_value=1,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )
    payment_date = forms.DateField(
        label="Date Paid",
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    payment_method = forms.ChoiceField(
        label="Payment Method",
        choices=Payment.METHOD_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    reference_number = forms.CharField(
        label="Reference / Transaction Number",
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. MTN MoMo transaction ID",
        }),
    )
    proof_of_payment = forms.FileField(
        label="Proof of Payment",
        required=False,
        widget=forms.ClearableFileInput(attrs={
            "class": "form-control",
            "accept": "image/*,.pdf",
        }),
        help_text="Screenshot or PDF of the transaction. Max 5 MB.",
    )
    notes = forms.CharField(
        label="Notes",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def clean_proof_of_payment(self):
        f = self.cleaned_data.get("proof_of_payment")
        if f and f.size > 5 * 1024 * 1024:
            raise forms.ValidationError("File must be under 5 MB.")
        return f
