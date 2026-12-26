import re
import re
from django import forms
from .models import User


ZAMBIA_PHONE_RE = re.compile(r"^\+?2609[567]\d{7}$")


def normalise_phone(raw: str) -> str:
    raw = raw.strip().replace(" ", "").replace("-", "")
    if raw.startswith("0"):
        raw = "+260" + raw[1:]
    elif raw.startswith("260") and not raw.startswith("+"):
        raw = "+" + raw
    return raw


# ---------------------------------------------------------------------------
# Email + Password forms (current login method)
# ---------------------------------------------------------------------------

class EmailLoginForm(forms.Form):
    email = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(attrs={
            "class": "form-control form-control-lg",
            "placeholder": "you@example.com",
            "autocomplete": "email",
        }),
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control form-control-lg",
            "placeholder": "Password",
            "autocomplete": "current-password",
        }),
    )


class RegisterEmailForm(forms.ModelForm):
    """Registration form: email, first/last name, NRC number, password."""

    first_name = forms.CharField(
        label="First name",
        max_length=75,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "autocomplete": "given-name",
        }),
    )
    last_name = forms.CharField(
        label="Last name",
        max_length=75,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "autocomplete": "family-name",
        }),
    )
    role = forms.ChoiceField(
        label="Role",
        choices=[
            ("", "— Select role —"),
            ("admin", "Admin"),
            ("staff", "Loan Officer"),
        ],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Choose a password",
        }),
    )
    password2 = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Repeat password",
        }),
    )

    class Meta:
        model = User
        fields = ["email", "nrc_number"]
        widgets = {
            "email": forms.EmailInput(attrs={
                "class": "form-control",
                "placeholder": "you@example.com",
            }),
            "nrc_number": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. 123456/78/1",
            }),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with that email already exists.")
        return email

    def clean_nrc_number(self):
        nrc = self.cleaned_data["nrc_number"].strip().upper()
        if not re.match(r"^\d{6}/\d{2}/\d$", nrc):
            raise forms.ValidationError("Enter a valid NRC number in the format 123456/78/1.")
        return nrc

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("password1")
        p2 = cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Passwords do not match.")
        if p1 and len(p1) < 8:
            self.add_error("password1", "Password must be at least 8 characters.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        first = self.cleaned_data.get("first_name", "").strip()
        last  = self.cleaned_data.get("last_name", "").strip()
        user.full_name = f"{first} {last}".strip()
        role = self.cleaned_data.get("role", "staff")
        user.role = role
        user.is_staff = True
        user.is_superuser = role == "admin"
        if commit:
            user.save()
        return user
        first = self.cleaned_data.get("first_name", "").strip()
        last  = self.cleaned_data.get("last_name", "").strip()
        user.full_name = f"{first} {last}".strip()
        role = self.cleaned_data.get("role", "borrower")
        user.role = role
        user.is_staff = role in ("admin", "staff")
        user.is_superuser = role == "admin"
        if commit:
            user.save()
        return user


# ---------------------------------------------------------------------------
# Phone / OTP forms (kept for later use)
# ---------------------------------------------------------------------------

class PhoneForm(forms.Form):
    phone = forms.CharField(
        max_length=20,
        label="Phone Number",
        widget=forms.TextInput(attrs={
            "class": "form-control form-control-lg",
            "placeholder": "e.g. 0971234567",
            "autocomplete": "tel",
        }),
    )

    def clean_phone(self):
        phone = normalise_phone(self.cleaned_data["phone"])
        if not ZAMBIA_PHONE_RE.match(phone):
            raise forms.ValidationError(
                "Enter a valid Zambian mobile number (MTN, Airtel, or Zamtel)."
            )
        return phone


class OTPForm(forms.Form):
    code = forms.CharField(
        max_length=10,
        label="Verification Code",
        widget=forms.TextInput(attrs={
            "class": "form-control form-control-lg text-center",
            "placeholder": "######",
            "autocomplete": "one-time-code",
            "inputmode": "numeric",
            "pattern": r"\d*",
        }),
    )

    def clean_code(self):
        code = self.cleaned_data["code"].strip()
        if not code.isdigit():
            raise forms.ValidationError("The code must contain digits only.")
        return code


class RegistrationForm(forms.ModelForm):
    first_name = forms.CharField(
        label="First name",
        max_length=75,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "autocomplete": "given-name",
        }),
    )
    last_name = forms.CharField(
        label="Last name",
        max_length=75,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "autocomplete": "family-name",
        }),
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "e.g. 0971234567",
        }),
    )

    class Meta:
        model = User
        fields = ["nrc_number"]
        widgets = {
            "nrc_number": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. 123456/78/1",
            }),
        }

    def clean_nrc_number(self):
        nrc = self.cleaned_data["nrc_number"].strip().upper()
        if not re.match(r"^\d{6}/\d{2}/\d$", nrc):
            raise forms.ValidationError("Enter a valid NRC number in the format 123456/78/1.")
        return nrc

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        if not phone:
            return phone
        phone = normalise_phone(phone)
        if not ZAMBIA_PHONE_RE.match(phone):
            raise forms.ValidationError("Enter a valid Zambian mobile number.")
        if User.objects.filter(phone=phone).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("That phone number is already registered.")
        return phone

    def save(self, commit=True):
        user = super().save(commit=False)
        first = self.cleaned_data.get("first_name", "").strip()
        last  = self.cleaned_data.get("last_name", "").strip()
        user.full_name = f"{first} {last}".strip()
        if commit:
            user.save()
        return user


class NRCDocumentForm(forms.ModelForm):
    from .models import NRCDocument

    class Meta:
        from .models import NRCDocument
        model = NRCDocument
        fields = ["front_image", "back_image", "selfie_image"]
        widgets = {
            "front_image": forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/*"}),
            "back_image": forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/*"}),
            "selfie_image": forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/*", "capture": "user"}),
        }

    def clean_front_image(self):
        return self._validate_image(self.cleaned_data.get("front_image"), "the front of your NRC")

    def clean_back_image(self):
        return self._validate_image(self.cleaned_data.get("back_image"), "the back of your NRC")

    def clean_selfie_image(self):
        return self._validate_image(self.cleaned_data.get("selfie_image"), "a clear photo of yourself")

    def _validate_image(self, img, label):
        if not img:
            raise forms.ValidationError(f"Please upload {label}.")
        if img.size > 5 * 1024 * 1024:
            raise forms.ValidationError(f"Image must be under 5 MB.")
        return img


# ---------------------------------------------------------------------------
# Admin: add loan officer
# ---------------------------------------------------------------------------

class AddLoanOfficerForm(forms.Form):
    first_name = forms.CharField(
        label="First name",
        max_length=75,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    last_name = forms.CharField(
        label="Last name",
        max_length=75,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    email = forms.EmailField(
        label="Email address",
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "officer@spf.com"}),
    )
    password = forms.CharField(
        label="Temporary password",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
        help_text="The officer should change this after first login.",
    )

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with that email already exists.")
        return email


# ---------------------------------------------------------------------------
# Admin: reset loan officer password
# ---------------------------------------------------------------------------

class ResetOfficerPasswordForm(forms.Form):
    new_password = forms.CharField(
        label="New password",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
        min_length=8,
    )
    confirm_password = forms.CharField(
        label="Confirm new password",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("new_password")
        p2 = cleaned.get("confirm_password")
        if p1 and p2 and p1 != p2:
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned
