import logging
from django.contrib import messages, auth
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods
from django.utils import timezone

from .forms import PhoneForm, OTPForm, RegistrationForm, NRCDocumentForm
from .models import User, OTPCode, NRCDocument
from .services import approve_nrc, reject_nrc
from .decorators import staff_required
from .sms import send_sms
from apps.audit.utils import log_action

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _create_and_send_otp(user):
    """Invalidate old OTPs, create a fresh one and send it via SMS."""
    OTPCode.objects.filter(user=user, is_used=False).update(is_used=True)
    otp = OTPCode.objects.create(user=user)
    send_sms(
        phone=user.phone or "",
        message=(
            f"Your Secure Path Finance verification code is: {otp.code}\n"
            f"It expires in 10 minutes. Do not share it with anyone."
        ),
    )
    return otp


# ---------------------------------------------------------------------------
# Step 1 — Enter phone number
# ---------------------------------------------------------------------------

@require_http_methods(["GET", "POST"])
def login_view(request):
    """
    Phone-number entry page.
    - If the number is registered → send OTP and go to verify page.
    - If not registered → redirect to register page with the number pre-filled.
    """
    if request.user.is_authenticated:
        return redirect("dashboard:home")

    form = PhoneForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        phone = form.cleaned_data["phone"]

        try:
            user = User.objects.get(phone=phone)
        except User.DoesNotExist:
            # New number — send to registration
            request.session["pending_phone"] = phone
            return redirect("accounts:register")

        _create_and_send_otp(user)
        request.session["otp_phone"] = phone
        request.session["otp_purpose"] = "login"
        return redirect("accounts:verify_otp")

    return render(request, "accounts/login.html", {"form": form})


# ---------------------------------------------------------------------------
# Step 2 — Verify OTP
# ---------------------------------------------------------------------------

@require_http_methods(["GET", "POST"])
def verify_otp_view(request):
    phone = request.session.get("otp_phone")
    purpose = request.session.get("otp_purpose", "login")

    if not phone:
        return redirect("accounts:login")

    form = OTPForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        code = form.cleaned_data["code"]

        try:
            user = User.objects.get(phone=phone)
        except User.DoesNotExist:
            messages.error(request, "Session expired. Please start again.")
            return redirect("accounts:login")

        otp = (
            OTPCode.objects
            .filter(user=user, is_used=False)
            .order_by("-created_at")
            .first()
        )

        if not otp or otp.code != code:
            messages.error(request, "Incorrect code. Please try again.")
            return render(request, "accounts/verify_otp.html", {
                "form": form, "phone": phone,
            })

        if otp.is_expired:
            messages.error(request, "That code has expired. Request a new one.")
            return render(request, "accounts/verify_otp.html", {
                "form": form, "phone": phone,
            })

        # Mark OTP used
        otp.is_used = True
        otp.save(update_fields=["is_used"])

        # Mark phone verified
        if not user.is_phone_verified:
            user.is_phone_verified = True
            user.save(update_fields=["is_phone_verified"])

        # Log them in
        user.backend = "apps.accounts.backends.PhoneOTPBackend"
        auth.login(request, user)
        log_action(action="account.login_otp", actor=user, request=request)

        # Clean up session keys
        request.session.pop("otp_phone", None)
        request.session.pop("otp_purpose", None)

        next_url = request.GET.get("next", "")
        if next_url:
            return redirect(next_url)
        return redirect("dashboard:home")

    return render(request, "accounts/verify_otp.html", {
        "form": form,
        "phone": phone,
    })


# ---------------------------------------------------------------------------
# Resend OTP
# ---------------------------------------------------------------------------

@require_http_methods(["POST"])
def resend_otp(request):
    phone = request.session.get("otp_phone")
    if not phone:
        return redirect("accounts:login")

    try:
        user = User.objects.get(phone=phone)
    except User.DoesNotExist:
        return redirect("accounts:login")

    _create_and_send_otp(user)
    messages.success(request, "A new code has been sent to your phone.")
    return redirect("accounts:verify_otp")


# ---------------------------------------------------------------------------
# Register — new user
# ---------------------------------------------------------------------------

@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")

    # Phone may have been carried over from login page
    prefill_phone = request.session.get("pending_phone", "")

    form = RegistrationForm(request.POST or None, initial={"phone": prefill_phone})
    if request.method == "POST" and form.is_valid():
        phone = form.cleaned_data.get("phone") or prefill_phone

        if not phone:
            form.add_error("phone", "A phone number is required.")
            return render(request, "accounts/register.html", {"form": form})

        # Create the user (no password needed)
        user = form.save(commit=False)
        user.phone = phone
        user.role = User.BORROWER
        user.set_unusable_password()
        user.save()

        log_action(action="account.registered", actor=user, target=user)

        # Send OTP to verify the number
        _create_and_send_otp(user)
        request.session["otp_phone"] = phone
        request.session["otp_purpose"] = "register"
        request.session.pop("pending_phone", None)

        messages.success(request, "Account created! Please verify your phone number.")
        return redirect("accounts:verify_otp")

    return render(request, "accounts/register.html", {
        "form": form,
        "prefill_phone": prefill_phone,
    })


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------

def logout_view(request):
    if request.user.is_authenticated:
        log_action(action="account.logout", actor=request.user, request=request)
        auth.logout(request)
    return redirect("accounts:login")


# ---------------------------------------------------------------------------
# Complete profile (stub — kept for URL compatibility)
# ---------------------------------------------------------------------------

def complete_profile(request):
    return redirect("dashboard:home")


# ---------------------------------------------------------------------------
# NRC document upload
# ---------------------------------------------------------------------------

@login_required
@require_http_methods(["GET", "POST"])
def submit_nrc(request):
    existing = getattr(request.user, "nrc_document", None)
    if existing and existing.status == NRCDocument.APPROVED:
        messages.info(request, "Your identity profile is already complete.")
        return redirect("dashboard:home")

    form = NRCDocumentForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        nrc = existing or NRCDocument(user=request.user)
        nrc.front_image = form.cleaned_data["front_image"]
        nrc.back_image = form.cleaned_data["back_image"]
        nrc.selfie_image = form.cleaned_data["selfie_image"]
        nrc.status = NRCDocument.PENDING
        nrc.rejection_reason = ""
        nrc.verified_at = None
        nrc.verified_by = None
        nrc.save()

        log_action(action="account.identity_submitted", actor=request.user, target=nrc)
        messages.success(
            request,
            "Your identity profile has been saved. You can now apply for a loan.",
        )
        return redirect("dashboard:home")

    return render(request, "accounts/submit_nrc.html", {"form": form, "existing": existing})


# ---------------------------------------------------------------------------
# Admin: NRC review
# ---------------------------------------------------------------------------

@staff_required
def nrc_review_list(request):
    pending = NRCDocument.objects.filter(status=NRCDocument.PENDING).select_related("user")
    return render(request, "accounts/admin/nrc_review_list.html", {"pending": pending})


@staff_required
@require_http_methods(["GET", "POST"])
def nrc_review_detail(request, pk):
    nrc = get_object_or_404(NRCDocument, pk=pk)
    if request.method == "POST":
        decision = request.POST.get("decision")
        if decision == "approve":
            approve_nrc(nrc, reviewer=request.user)
            messages.success(request, f"NRC approved for {nrc.user}.")
        elif decision == "reject":
            reason = request.POST.get("reason", "").strip()
            if not reason:
                messages.error(request, "A rejection reason is required.")
                return render(request, "accounts/admin/nrc_review_detail.html", {"nrc": nrc})
            reject_nrc(nrc, reviewer=request.user, reason=reason)
            messages.warning(request, f"NRC rejected for {nrc.user}.")
        return redirect("accounts:nrc_review_list")
    return render(request, "accounts/admin/nrc_review_detail.html", {"nrc": nrc})


# ---------------------------------------------------------------------------
# Private media serving
# ---------------------------------------------------------------------------

@login_required
def serve_private_media(request, filepath):
    import os
    import mimetypes
    from django.http import FileResponse, Http404
    from django.conf import settings

    full_path = os.path.normpath(os.path.join(settings.MEDIA_ROOT, filepath))

    if not full_path.startswith(str(settings.MEDIA_ROOT)):
        raise Http404
    if not os.path.exists(full_path):
        raise Http404

    user = request.user
    if user.role == User.BORROWER:
        media_root = str(settings.MEDIA_ROOT)
        allowed_prefixes = [
            os.path.join(media_root, "nrc", f"user_{user.pk}"),
            os.path.join(media_root, "proof_of_payment", f"user_{user.pk}"),
        ]
        allowed = any(full_path.startswith(p) for p in allowed_prefixes)

        if not allowed:
            rel_parts = os.path.relpath(full_path, media_root).replace("\\", "/").split("/")
            collateral_folders = {"collateral_photos", "collateral_videos", "proof_of_ownership"}
            if (
                len(rel_parts) >= 3
                and rel_parts[0] in collateral_folders
                and rel_parts[1].startswith("loan_")
            ):
                from apps.loans.models import LoanApplication
                try:
                    app_id = int(rel_parts[1].split("_", 1)[1])
                except (IndexError, ValueError):
                    app_id = None
                allowed = app_id is not None and LoanApplication.objects.filter(
                    pk=app_id, borrower=user
                ).exists()

        if not allowed:
            raise Http404

    content_type, _ = mimetypes.guess_type(full_path)
    return FileResponse(open(full_path, "rb"), content_type=content_type or "application/octet-stream")
