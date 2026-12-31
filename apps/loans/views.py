from decimal import Decimal
import os, uuid
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods
from django.core.files.base import ContentFile

from apps.accounts.decorators import staff_required
from apps.collateral.models import CollateralItem
from apps.audit.utils import log_action

from .models import LoanApplication, LoanProduct
from .forms import LoanApplicationForm, CollateralForm, ApprovalForm, RejectionForm
from .services import (
    submit_application, approve_application,
    reject_application, record_disbursement,
)


# ---------------------------------------------------------------------------
# Helpers — temporary file storage so uploaded images survive validation errors
# ---------------------------------------------------------------------------

def _save_tmp_files(files, session, key):
    """Save uploaded files to the storage backend and store names in the session."""
    from django.core.files.storage import default_storage
    paths = []
    for f in files:
        ext = os.path.splitext(f.name)[1]
        name = default_storage.save(f"tmp/{uuid.uuid4().hex}{ext}", f)
        paths.append({"path": name, "name": f.name})
    session[key] = paths
    session.modified = True


def _load_tmp_files(session, key):
    """Re-open previously saved temp files as file-like objects."""
    from django.core.files.storage import default_storage
    from django.core.files.uploadedfile import SimpleUploadedFile
    result = []
    for item in session.get(key, []):
        if default_storage.exists(item["path"]):
            with default_storage.open(item["path"], "rb") as f:
                result.append(SimpleUploadedFile(item["name"], f.read()))
    return result


def _clear_tmp_files(session, *keys):
    """Delete temp files and remove session keys."""
    from django.core.files.storage import default_storage
    for key in keys:
        for item in session.pop(key, []):
            try:
                default_storage.delete(item["path"])
            except OSError:
                pass
    session.modified = True


# ===========================================================================
# BORROWER VIEWS
# ===========================================================================

@login_required
@require_http_methods(["GET", "POST"])
def apply_step1(request):
    """Single-page loan application."""
    if getattr(request.user, "nrc_document", None) is None:
        messages.info(
            request,
            "Please set up your identity profile — your NRC and a photo of "
            "yourself — before you can apply for a loan.",
        )
        return redirect("accounts:submit_nrc")

    # Block if borrower has an active/outstanding loan
    outstanding_statuses = [
        LoanApplication.APPLIED,
        LoanApplication.APPROVED,
        LoanApplication.DISBURSED,
        LoanApplication.REPAYING,
    ]
    outstanding = LoanApplication.objects.filter(
        borrower=request.user,
        status__in=outstanding_statuses,
    ).first()

    if outstanding:
        messages.error(
            request,
            f"You already have an outstanding loan (Application #{outstanding.pk} — "
            f"{outstanding.borrower_status_label}). "
            f"You cannot apply for a new loan until your current one is fully repaid."
        )
        return redirect("loans:my_applications")

    # Restore any previously saved temp files so the user sees them on re-render
    saved_photos = _load_tmp_files(request.session, "_tmp_photos")
    saved_video  = _load_tmp_files(request.session, "_tmp_video")
    saved_proof  = _load_tmp_files(request.session, "_tmp_proof")

    form = LoanApplicationForm(request.POST or None, request.FILES or None)

    if request.method == "POST":
        # Collect uploaded files — fall back to previously saved ones if none uploaded
        photos = request.FILES.getlist("photos") or saved_photos
        video  = request.FILES.get("video")  or (saved_video[0]  if saved_video  else None)
        proof  = request.FILES.get("proof_of_ownership") or (saved_proof[0] if saved_proof else None)

        COLLATERAL_THRESHOLD = Decimal("500")

        if form.is_valid():
            d = form.cleaned_data
            needs_collateral = d["requested_amount"] > COLLATERAL_THRESHOLD

            # Enforce 3-photo minimum only when collateral is required
            if needs_collateral and len(photos) < 3:
                form.add_error("photos", "Please upload at least 3 photos (front, back and sides).")
            else:
                product = LoanProduct.objects.filter(is_active=True).first()

                app = submit_application(
                    borrower=request.user,
                    product=product,
                    requested_amount=d["requested_amount"],
                    requested_period_months=d["requested_period_months"],
                    purpose=d["purpose"],
                    request=request,
                )

                app.employment_status = d.get("employment_status", "")
                app.monthly_income    = d.get("monthly_income")
                app.contact_phone     = d.get("contact_phone", "")
                app.employer_name     = d.get("employer_name", "")
                app.employer_address  = d.get("employer_address", "")
                app.employer_hr_name  = d.get("employer_hr_name", "")
                app.employer_hr_phone = d.get("employer_hr_phone", "")
                app.employer_hr_email = d.get("employer_hr_email", "")
                app.employee_number   = d.get("employee_number", "")
                app.save(update_fields=[
                    "employment_status", "monthly_income", "contact_phone",
                    "employer_name", "employer_address", "employer_hr_name",
                    "employer_hr_phone", "employer_hr_email", "employee_number",
                    "updated_at",
                ])

                if needs_collateral:
                    collateral = CollateralItem(
                        application=app,
                        category=d["collateral_category"],
                        description=d["collateral_description"],
                        estimated_value_zmw=d["estimated_value"],
                    )
                    if len(photos) > 0: collateral.photo_1 = photos[0]
                    if len(photos) > 1: collateral.photo_2 = photos[1]
                    if len(photos) > 2: collateral.photo_3 = photos[2]
                    if len(photos) > 3: collateral.photo_4 = photos[3]
                    if proof:  collateral.proof_of_ownership_doc = proof
                    if video:  collateral.video = video
                    collateral.delivery_method = d.get("delivery_method", "yango_self")
                    collateral.save()

                # Clean up temp files
                _clear_tmp_files(request.session, "_tmp_photos", "_tmp_video", "_tmp_proof")

                messages.success(
                    request,
                    f"Your application #{app.pk} has been submitted. "
                    "We will review it and notify you."
                )
                return redirect("loans:my_applications")

        # Validation failed — save any newly uploaded files so they survive the reload
        if request.FILES.getlist("photos"):
            _save_tmp_files(request.FILES.getlist("photos"), request.session, "_tmp_photos")
        if request.FILES.get("video"):
            _save_tmp_files([request.FILES["video"]], request.session, "_tmp_video")
        if request.FILES.get("proof_of_ownership"):
            _save_tmp_files([request.FILES["proof_of_ownership"]], request.session, "_tmp_proof")

    return render(request, "loans/apply.html", {
        "form": form,
        "saved_photo_count": len(saved_photos),
        "has_saved_video": bool(saved_video),
        "has_saved_proof": bool(saved_proof),
        "collateral_threshold": 500,
    })


def apply_step2(request):
    return redirect("loans:apply_step1")


@login_required
def my_applications(request):
    applications = (
        LoanApplication.objects
        .filter(borrower=request.user)
        .prefetch_related("collateral_items")
        .order_by("-applied_at")
    )
    outstanding_statuses = [
        LoanApplication.APPLIED,
        LoanApplication.APPROVED,
        LoanApplication.DISBURSED,
        LoanApplication.REPAYING,
    ]
    has_outstanding = applications.filter(status__in=outstanding_statuses).exists()
    return render(request, "loans/my_applications.html", {
        "applications": applications,
        "has_outstanding": has_outstanding,
    })


@login_required
def application_detail_borrower(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk, borrower=request.user)
    collateral = app.collateral_items.first()
    return render(request, "loans/application_detail_borrower.html", {
        "app": app,
        "collateral": collateral,
    })


# ===========================================================================
# LOAN OFFICER VIEWS
# ===========================================================================

@staff_required
def officer_application_list(request):
    status_filter = request.GET.get("status", "")
    qs = (
        LoanApplication.objects
        .select_related("borrower", "loan_officer")
        .prefetch_related("collateral_items")
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    else:
        qs = qs.exclude(status__in=[LoanApplication.CLOSED, LoanApplication.DEFAULTED])

    return render(request, "loans/officer/application_list.html", {
        "applications": qs,
        "status_filter": status_filter,
        "status_choices": LoanApplication.STATUS_CHOICES,
    })


@staff_required
def officer_application_detail(request, pk):
    app = get_object_or_404(
        LoanApplication.objects
        .select_related("borrower", "loan_officer")
        .prefetch_related("collateral_items"),
        pk=pk,
    )
    collateral = app.collateral_items.first()

    approval_form = ApprovalForm(prefix="approve", initial={
        "approved_amount": app.requested_amount,
        "period_weeks": app.requested_period_months,
        "interest_rate_percent": "15.00",
    })
    rejection_form = RejectionForm(prefix="reject")

    return render(request, "loans/officer/application_detail.html", {
        "app": app,
        "collateral": collateral,
        "approval_form": approval_form,
        "rejection_form": rejection_form,
    })


@staff_required
@require_http_methods(["POST"])
def approve_loan(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk)
    if app.status != LoanApplication.APPLIED:
        messages.error(request, "Only pending applications can be approved.")
        return redirect("loans:officer_application_detail", pk=pk)

    form = ApprovalForm(request.POST, prefix="approve")
    if form.is_valid():
        approve_application(
            application=app,
            officer=request.user,
            approved_amount=form.cleaned_data["approved_amount"],
            period_weeks=form.cleaned_data["period_weeks"],
            interest_rate_percent=form.cleaned_data["interest_rate_percent"],
            notes=form.cleaned_data.get("notes", ""),
            request=request,
        )
        messages.success(request, f"Application #{pk} approved. The borrower has been notified by SMS.")
    else:
        messages.error(request, "Please correct the approval form errors.")
        return redirect("loans:officer_application_detail", pk=pk)

    return redirect("loans:officer_application_list")


@staff_required
@require_http_methods(["POST"])
def reject_loan(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk)
    form = RejectionForm(request.POST, prefix="reject")
    if form.is_valid():
        reject_application(
            app,
            request.user,
            form.cleaned_data["reason"],
            notes=form.cleaned_data.get("notes", ""),
            request=request,
        )
        messages.warning(request, f"Application #{pk} has been rejected. The borrower has been notified.")
        return redirect("loans:officer_application_list")
    messages.error(request, "A rejection reason is required.")
    return redirect("loans:officer_application_detail", pk=pk)


@staff_required
@require_http_methods(["POST"])
def disburse_loan(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk)
    if app.status != LoanApplication.APPROVED:
        messages.error(request, "Only approved applications can be disbursed.")
        return redirect("loans:officer_application_detail", pk=pk)
    record_disbursement(app, request.user, request=request)
    messages.success(request, f"Loan #{pk} marked as disbursed.")
    return redirect("loans:officer_application_detail", pk=pk)


@staff_required
@require_http_methods(["POST"])
def set_yango_cost(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk)
    collateral = app.collateral_items.first()
    if not collateral:
        messages.error(request, "No collateral found.")
        return redirect("loans:officer_application_detail", pk=pk)
    try:
        cost = Decimal(request.POST.get("yango_cost", "0"))
        if cost <= 0:
            raise ValueError
    except (ValueError, Exception):
        messages.error(request, "Enter a valid fare amount.")
        return redirect("loans:officer_application_detail", pk=pk)

    collateral.yango_delivery_cost_zmw = cost
    collateral.save(update_fields=["yango_delivery_cost_zmw"])

    if app.total_repayable:
        app.total_repayable += cost
        app.save(update_fields=["total_repayable", "updated_at"])

    log_action(
        action="collateral.yango_cost_added",
        actor=request.user,
        target=collateral,
        after={"yango_cost": str(cost)},
        request=request,
    )
    messages.success(request, f"Yango fare of ZMW {cost} recorded.")
    return redirect("loans:officer_application_detail", pk=pk)


@staff_required
@require_http_methods(["POST"])
def verify_employer(request, pk):
    from django.utils import timezone
    app = get_object_or_404(LoanApplication, pk=pk)
    app.employer_verified    = True
    app.employer_verified_by = request.user
    app.employer_verified_at = timezone.now()
    app.save(update_fields=["employer_verified", "employer_verified_by", "employer_verified_at", "updated_at"])
    messages.success(request, f"Employment verified for {app.borrower.full_name}.")
    return redirect("loans:officer_application_detail", pk=pk)


@staff_required
def salary_deduction_letter(request, pk):
    from django.http import HttpResponse
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from django.utils import timezone
    import io

    app = get_object_or_404(LoanApplication, pk=pk)
    borrower = app.borrower

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            rightMargin=2*cm, leftMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)

    styles = getSampleStyleSheet()
    heading = ParagraphStyle("heading", parent=styles["Heading1"],
                             fontSize=14, alignment=TA_CENTER, spaceAfter=6)
    normal  = ParagraphStyle("normal", parent=styles["Normal"],
                             fontSize=10, spaceAfter=6, leading=14)
    bold    = ParagraphStyle("bold", parent=normal, fontName="Helvetica-Bold")
    center  = ParagraphStyle("center", parent=normal, alignment=TA_CENTER)

    today = timezone.now().strftime("%d %B %Y")
    story = []

    # Header
    story.append(Paragraph("SECURE PATH FINANCE LTD", heading))
    story.append(Paragraph("Collateral-Backed Lending — Lusaka, Zambia", center))
    story.append(Spacer(1, 0.4*cm))
    story.append(Paragraph(f"Date: {today}", normal))
    story.append(Spacer(1, 0.3*cm))

    # Addressee
    story.append(Paragraph("To:", bold))
    story.append(Paragraph(f"The Human Resources Manager", normal))
    story.append(Paragraph(f"<b>{app.employer_name or 'The Employer'}</b>", normal))
    if app.employer_address:
        story.append(Paragraph(app.employer_address, normal))
    story.append(Spacer(1, 0.3*cm))

    # Subject
    story.append(Paragraph(
        f"<b>RE: SALARY DEDUCTION REQUEST — {borrower.full_name.upper()}"
        f"{'  |  EMP NO. ' + app.employee_number if app.employee_number else ''}</b>",
        normal
    ))
    story.append(Spacer(1, 0.3*cm))

    # Body
    story.append(Paragraph("Dear HR Manager,", normal))
    story.append(Paragraph(
        f"We write to inform you that <b>{borrower.full_name}</b>, an employee of your organisation, "
        f"obtained a loan from Secure Path Finance Ltd on <b>{app.applied_at.strftime('%d %B %Y')}</b>. "
        f"The loan details are as follows:",
        normal
    ))

    # Loan table
    data = [
        ["Loan Reference", f"#{app.pk}"],
        ["Borrower", borrower.full_name],
        ["NRC Number", borrower.nrc_number or "—"],
        ["Employee Number", app.employee_number or "—"],
        ["Loan Amount", f"ZMW {app.approved_amount or app.requested_amount:,.2f}"],
        ["Total Repayable", f"ZMW {app.total_repayable or '—':,.2f}" if app.total_repayable else "ZMW —"],
        ["Loan Status", app.get_status_display()],
    ]
    table = Table(data, colWidths=[6*cm, 10*cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0ede6")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#fafaf8")]),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(table)
    story.append(Spacer(1, 0.4*cm))

    story.append(Paragraph(
        f"As of the date of this letter, the above loan is outstanding. "
        f"We kindly request that your organisation deduct the outstanding amount from "
        f"<b>{borrower.full_name}'s</b> salary and remit it to Secure Path Finance Ltd "
        f"via the following details:",
        normal
    ))

    payment_data = [
        ["Mobile Money", "Secure Path Finance — 0971 000 000"],
        ["Bank", "Zanaco — Account No. 1234567890"],
        ["Reference", f"LOAN#{app.pk}/{borrower.full_name.replace(' ', '')}"],
    ]
    ptable = Table(payment_data, colWidths=[4*cm, 12*cm])
    ptable.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0c1520")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
    ]))
    story.append(ptable)
    story.append(Spacer(1, 0.4*cm))

    story.append(Paragraph(
        "Should you require any further information, please do not hesitate to contact us.",
        normal
    ))
    story.append(Spacer(1, 0.6*cm))
    story.append(Paragraph("Yours faithfully,", normal))
    story.append(Spacer(1, 1*cm))
    story.append(Paragraph("<b>Secure Path Finance Ltd</b>", normal))
    story.append(Paragraph("Tel: +260 971 000 000  |  Email: info@securepathfinance.zm", normal))
    story.append(Paragraph("Lusaka, Zambia", normal))

    doc.build(story)
    buffer.seek(0)

    filename = f"salary_deduction_loan_{app.pk}_{borrower.full_name.replace(' ', '_')}.pdf"
    response = HttpResponse(buffer, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
    app = get_object_or_404(LoanApplication, pk=pk)
    collateral = app.collateral_items.first()
    if not collateral:
        messages.error(request, "No collateral found.")
        return redirect("loans:officer_application_detail", pk=pk)
    try:
        cost = Decimal(request.POST.get("yango_cost", "0"))
        if cost <= 0:
            raise ValueError
    except (ValueError, Exception):
        messages.error(request, "Enter a valid fare amount.")
        return redirect("loans:officer_application_detail", pk=pk)

    collateral.yango_delivery_cost_zmw = cost
    collateral.save(update_fields=["yango_delivery_cost_zmw"])

    # Add to total_repayable whether it's set or not
    if app.total_repayable:
        app.total_repayable += cost
        app.save(update_fields=["total_repayable", "updated_at"])
    # If total_repayable not yet set (fare recorded before approval),
    # it will be picked up when the officer approves via the receipt display.

    log_action(
        action="collateral.yango_cost_added",
        actor=request.user,
        target=collateral,
        after={"yango_cost": str(cost)},
        request=request,
    )
    messages.success(request, f"Yango fare of ZMW {cost} recorded.")
    return redirect("loans:officer_application_detail", pk=pk)


# ===========================================================================
# BORROWER PROFILES (staff)
# ===========================================================================

_DISBURSED_STATES = {
    LoanApplication.DISBURSED,
    LoanApplication.REPAYING,
    LoanApplication.CLOSED,
    LoanApplication.DEFAULTED,
}
_ACTIVE_STATES = {
    LoanApplication.APPROVED,
    LoanApplication.DISBURSED,
    LoanApplication.REPAYING,
    LoanApplication.DEFAULTED,
}


def _borrower_snapshot(borrower):
    applications = (
        LoanApplication.objects
        .filter(borrower=borrower)
        .select_related("product")
        .prefetch_related("collateral_items")
        .order_by("-applied_at")
    )
    total_borrowed = Decimal("0")
    outstanding = Decimal("0")
    active_loans = 0
    collateral_items = []

    for app in applications:
        if app.status in _DISBURSED_STATES:
            total_borrowed += app.approved_amount or app.requested_amount
        if app.status in _ACTIVE_STATES:
            active_loans += 1
        collateral_items.extend(app.collateral_items.all())

    return {
        "applications": applications,
        "collateral_items": collateral_items,
        "loan_count": len(applications),
        "active_loans": active_loans,
        "total_borrowed": total_borrowed,
        "outstanding": outstanding,
        "collateral_count": len(collateral_items),
        "collateral_value": sum(
            (item.estimated_value_zmw for item in collateral_items), Decimal("0")
        ),
    }


@staff_required
def borrower_list(request):
    from apps.accounts.models import User
    borrowers = User.objects.filter(role=User.BORROWER).order_by("full_name")
    rows = []
    for borrower in borrowers:
        snapshot = _borrower_snapshot(borrower)
        rows.append({
            "borrower": borrower,
            "identity": getattr(borrower, "nrc_document", None),
            "loan_count": snapshot["loan_count"],
            "active_loans": snapshot["active_loans"],
            "outstanding": snapshot["outstanding"],
        })
    return render(request, "loans/officer/borrower_list.html", {
        "rows": rows,
        "total_borrowers": len(rows),
        "total_outstanding": sum((r["outstanding"] for r in rows), Decimal("0")),
    })


@staff_required
def borrower_profile(request, pk):
    from apps.accounts.models import User
    borrower = get_object_or_404(User, pk=pk)
    snapshot = _borrower_snapshot(borrower)
    return render(request, "loans/officer/borrower_profile.html", {
        "borrower": borrower,
        "identity": getattr(borrower, "nrc_document", None),
        "applications": snapshot["applications"],
        "collateral_items": snapshot["collateral_items"],
        "stats": {
            "loan_count": snapshot["loan_count"],
            "active_loans": snapshot["active_loans"],
            "total_borrowed": snapshot["total_borrowed"],
            "outstanding": snapshot["outstanding"],
            "collateral_count": snapshot["collateral_count"],
            "collateral_value": snapshot["collateral_value"],
        },
    })
