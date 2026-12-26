import logging
from django.contrib import messages, auth
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods
from django_ratelimit.decorators import ratelimit

from .forms import EmailLoginForm, RegisterEmailForm, OTPForm, NRCDocumentForm, AddLoanOfficerForm, ResetOfficerPasswordForm
from .models import User, OTPCode, NRCDocument
from .services import approve_nrc, reject_nrc
from .decorators import staff_required
from apps.audit.utils import log_action

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Login — email + password
# ---------------------------------------------------------------------------

@ratelimit(key="ip", rate="10/m", method="POST", block=False)
@ratelimit(key="post:email", rate="5/m", method="POST", block=False)
@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")

    form = EmailLoginForm(request.POST or None)

    if getattr(request, "limited", False):
        log_action(action="account.login_throttled", request=request)
        messages.error(request, "Too many attempts. Please wait a minute and try again.")
        return render(request, "accounts/login.html", {"form": form})

    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        password = form.cleaned_data["password"]

        user = auth.authenticate(request, email=email, password=password)
        if user is None:
            messages.error(request, "Incorrect email or password.")
            return render(request, "accounts/login.html", {"form": form})

        auth.login(request, user)
        log_action(action="account.login", actor=user, request=request)

        # Only ever redirect to a same-host URL (blocks open-redirect phishing).
        next_url = request.GET.get("next", "")
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)
        return redirect("dashboard:home")

    return render(request, "accounts/login.html", {"form": form})


# ---------------------------------------------------------------------------
# Register — email + password
# ---------------------------------------------------------------------------

@ratelimit(key="ip", rate="5/h", method="POST", block=False)
@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")

    form = RegisterEmailForm(request.POST or None)

    if getattr(request, "limited", False):
        log_action(action="account.register_throttled", request=request)
        messages.error(request, "Too many sign-up attempts. Please try again later.")
        return render(request, "accounts/register.html", {"form": form})

    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        user.email = form.cleaned_data["email"].lower()
        user.set_password(form.cleaned_data["password1"])
        user.save()

        log_action(action="account.registered", actor=user, target=user)
        user.backend = "apps.accounts.backends.EmailBackend"
        auth.login(request, user)
        messages.success(request, f"Account created for {user.full_name}.")
        return redirect("dashboard:home")

    return render(request, "accounts/register.html", {"form": form})


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------

def logout_view(request):
    if request.user.is_authenticated:
        log_action(action="account.logout", actor=request.user, request=request)
        auth.logout(request)
    return redirect("accounts:login")


# ---------------------------------------------------------------------------
# OTP stubs (kept for URL compatibility)
# ---------------------------------------------------------------------------

def verify_otp_view(request):
    return redirect("accounts:login")

def resend_otp(request):
    return redirect("accounts:login")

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

    media_root = os.path.realpath(str(settings.MEDIA_ROOT))
    full_path = os.path.realpath(os.path.join(media_root, filepath))

    # Containment check — defeats "../" traversal and symlink escapes.
    try:
        if os.path.commonpath([media_root, full_path]) != media_root:
            raise Http404
    except ValueError:
        raise Http404
    if not os.path.isfile(full_path):
        raise Http404

    user = request.user
    if user.role == User.BORROWER:
        allowed_prefixes = [
            os.path.join(media_root, "nrc", f"user_{user.pk}"),
            os.path.join(media_root, "proof_of_payment", f"user_{user.pk}"),
        ]
        allowed = any(
            full_path == p or full_path.startswith(p + os.sep) for p in allowed_prefixes
        )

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
    response = FileResponse(
        open(full_path, "rb"), content_type=content_type or "application/octet-stream"
    )
    response["X-Content-Type-Options"] = "nosniff"
    if not (content_type or "").startswith("image/"):
        # Force download for non-images so uploaded docs can't render inline.
        response["Content-Disposition"] = (
            f'attachment; filename="{os.path.basename(full_path)}"'
        )
    return response


# ---------------------------------------------------------------------------
# Admin: user management
# ---------------------------------------------------------------------------

from .decorators import admin_required

@login_required
def admin_user_list(request):
    if request.user.role not in (User.ADMIN, User.MANAGER):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    officers  = User.objects.filter(role__in=[User.STAFF, User.ADMIN, User.MANAGER]).order_by("full_name")
    borrowers = User.objects.filter(role=User.BORROWER).order_by("full_name")
    return render(request, "accounts/admin/user_list.html", {
        "officers": officers,
        "borrowers": borrowers,
    })


@login_required
@require_http_methods(["GET", "POST"])
def admin_add_officer(request):
    # Both admin and manager can add staff accounts
    if request.user.role not in (User.ADMIN, User.MANAGER):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied

    form = AddLoanOfficerForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        role = d["role"]
        user = User(
            email=d["email"].lower(),
            full_name=f"{d['first_name'].strip()} {d['last_name'].strip()}",
            role=role,
            is_staff=role in ("admin", "staff"),
            is_superuser=role == "admin",
            is_active=True,
        )
        user.set_password(d["password"])
        user.save()
        log_action(action="admin.officer_added", actor=request.user, target=user, request=request)
        messages.success(request, f"{user.full_name} ({user.get_role_display()}) created successfully.")
        return redirect("accounts:admin_user_list")
    return render(request, "accounts/admin/add_officer.html", {"form": form})


@login_required
@require_http_methods(["POST"])
def admin_remove_officer(request, pk):
    if request.user.role not in (User.ADMIN, User.MANAGER):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    officer = get_object_or_404(User, pk=pk, role__in=[User.STAFF, User.ADMIN, User.MANAGER])
    if officer == request.user:
        messages.error(request, "You cannot remove your own account.")
        return redirect("accounts:admin_user_list")
    name = officer.full_name
    officer.delete()
    log_action(action="admin.officer_removed", actor=request.user, request=request)
    messages.warning(request, f"Account for {name} has been removed.")
    return redirect("accounts:admin_user_list")


@login_required
@require_http_methods(["GET", "POST"])
def admin_reset_password(request, pk):
    if request.user.role not in (User.ADMIN, User.MANAGER):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    officer = get_object_or_404(User, pk=pk, role__in=[User.STAFF, User.ADMIN, User.MANAGER])
    form = ResetOfficerPasswordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        officer.set_password(form.cleaned_data["new_password"])
        officer.save(update_fields=["password"])
        log_action(action="admin.password_reset", actor=request.user, target=officer, request=request)
        messages.success(request, f"Password reset for {officer.full_name}.")
        return redirect("accounts:admin_user_list")
    return render(request, "accounts/admin/reset_password.html", {
        "form": form,
        "officer": officer,
    })
