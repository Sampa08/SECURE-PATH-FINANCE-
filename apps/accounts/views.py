import logging
from django.contrib import messages, auth
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods

from .forms import EmailLoginForm, RegisterEmailForm, NRCDocumentForm
from .models import User, NRCDocument
from .services import approve_nrc, reject_nrc
from .decorators import staff_required
from apps.audit.utils import log_action

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------

@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")

    form = RegisterEmailForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        user.email = form.cleaned_data["email"].lower()
        user.set_password(form.cleaned_data["password1"])
        user.role = User.BORROWER
        user.save()

        log_action(action="account.registered", actor=user, target=user)

        # Log them straight in
        user.backend = "apps.accounts.backends.EmailBackend"
        auth.login(request, user)
        messages.success(
            request,
            "Account created! Please set up your identity profile — upload your "
            "NRC and a photo of yourself — to continue.",
        )
        return redirect("accounts:submit_nrc")

    return render(request, "accounts/register.html", {"form": form})


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")

    form = EmailLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        password = form.cleaned_data["password"]

        user = auth.authenticate(request, email=email, password=password)
        if user is None:
            messages.error(request, "Incorrect email or password.")
            return render(request, "accounts/login.html", {"form": form})

        auth.login(request, user)
        log_action(action="account.login", actor=user, request=request)

        next_url = request.GET.get("next", "")
        if next_url:
            return redirect(next_url)
        return redirect("dashboard:home")

    return render(request, "accounts/login.html", {"form": form})


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------

def logout_view(request):
    if request.user.is_authenticated:
        log_action(action="account.logout", actor=request.user, request=request)
        auth.logout(request)
    return redirect("accounts:login")


# ---------------------------------------------------------------------------
# NRC document upload
# ---------------------------------------------------------------------------

@login_required
@require_http_methods(["GET", "POST"])
def submit_nrc(request):
    """Borrower identity profile — NRC (front & back) plus a photo of themselves."""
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
            # Collateral files are stored per application: <folder>/loan_<id>/<file>.
            # Allow a borrower to read only files belonging to their own applications.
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


# ---------------------------------------------------------------------------
# Stubs kept for OTP flow (Module 2+)
# ---------------------------------------------------------------------------

def verify_otp_view(request):
    return redirect("accounts:login")

def resend_otp(request):
    return redirect("accounts:login")

def complete_profile(request):
    return redirect("dashboard:home")
