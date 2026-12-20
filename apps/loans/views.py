from decimal import Decimal
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import staff_required, borrower_required
from apps.collateral.models import CollateralItem, CollateralInspection
from apps.audit.utils import log_action

from .models import LoanApplication, LoanProduct, LoanOffer
from .forms import (
    LoanApplicationForm, CollateralForm, InspectionForm,
    LoanOfferForm, RejectionForm,
)
from .services import (
    submit_application, mark_inspected, reject_application,
    create_offer, borrower_respond_to_offer, record_disbursement,
)


# ===========================================================================
# BORROWER VIEWS
# ===========================================================================

@login_required
@login_required
@require_http_methods(["GET", "POST"])
def apply_step1(request):
    """Single-page loan application for borrowers with a complete identity profile."""
    if getattr(request.user, "nrc_document", None) is None:
        messages.info(
            request,
            "Please set up your identity profile — your NRC and a photo of "
            "yourself — before you can apply for a loan.",
        )
        return redirect("accounts:submit_nrc")

    form = LoanApplicationForm(request.POST or None, request.FILES or None)

    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        product = LoanProduct.objects.filter(is_active=True).first()

        # Create application
        app = submit_application(
            borrower=request.user,
            product=product,
            requested_amount=d["requested_amount"],
            requested_period_months=d["requested_period_months"],
            purpose=d["purpose"],
            request=request,
        )

        # Save extra fields on the application
        app.employment_status = d.get("employment_status", "")
        app.monthly_income = d.get("monthly_income")
        app.contact_phone = d.get("contact_phone", "")
        app.save(update_fields=["employment_status", "monthly_income",
                                 "contact_phone", "updated_at"])

        # Save collateral — handle multiple photos from single upload field
        from apps.collateral.models import CollateralItem
        photos = request.FILES.getlist("photos")
        if len(photos) < 3:
            form.add_error("photos", "Please upload at least 3 photos (front, back and sides).")
            return render(request, "loans/apply.html", {"form": form})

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
        if d.get("proof_of_ownership"):
            collateral.proof_of_ownership_doc = d["proof_of_ownership"]
        if d.get("video"):
            collateral.video = d["video"]
        collateral.delivery_method = d.get("delivery_method", "yango_self")
        collateral.save()

        messages.success(
            request,
            f"Your application #{app.pk} has been submitted. "
            "A loan officer will review it and contact you."
        )
        return redirect("loans:my_applications")

    return render(request, "loans/apply.html", {"form": form})


def apply_step2(request):
    return redirect("loans:apply_step1")


@login_required
def my_applications(request):
    """Borrower's list of their own applications."""
    applications = (
        LoanApplication.objects
        .filter(borrower=request.user)
        .prefetch_related("collateral_items")
        .select_related("offer")
        .order_by("-applied_at")
    )
    return render(request, "loans/my_applications.html", {"applications": applications})


@login_required
def application_detail_borrower(request, pk):
    """Borrower view of a single application."""
    app = get_object_or_404(LoanApplication, pk=pk, borrower=request.user)
    collateral = app.collateral_items.first()
    offer = getattr(app, "offer", None)
    return render(request, "loans/application_detail_borrower.html", {
        "app": app,
        "collateral": collateral,
        "offer": offer,
    })


@login_required
@require_http_methods(["POST"])
def respond_to_offer(request, pk):
    """Borrower accepts or declines an offer."""
    app = get_object_or_404(LoanApplication, pk=pk, borrower=request.user)
    offer = get_object_or_404(LoanOffer, application=app)

    if offer.borrower_response != LoanOffer.PENDING:
        messages.error(request, "You have already responded to this offer.")
        return redirect("loans:application_detail_borrower", pk=pk)

    response = request.POST.get("response")
    if response not in (LoanOffer.ACCEPTED, LoanOffer.DECLINED):
        messages.error(request, "Invalid response.")
        return redirect("loans:application_detail_borrower", pk=pk)

    borrower_respond_to_offer(offer, response, request=request)

    if response == LoanOffer.ACCEPTED:
        messages.success(
            request,
            "You have accepted the offer. Please visit our office to sign the agreement."
        )
    else:
        messages.info(request, "You have declined the offer.")

    return redirect("loans:my_applications")


# ===========================================================================
# LOAN OFFICER VIEWS
# ===========================================================================

@staff_required
def officer_application_list(request):
    """All applications — filterable by status."""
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
    """Full application detail for officer review."""
    app = get_object_or_404(
        LoanApplication.objects.select_related("borrower", "loan_officer")
        .prefetch_related("collateral_items__inspection"),
        pk=pk
    )
    collateral = app.collateral_items.first()
    inspection = getattr(collateral, "inspection", None) if collateral else None
    offer = getattr(app, "offer", None)
    agreement = getattr(app, "agreement", None)

    inspection_form = InspectionForm(prefix="insp")
    offer_form = LoanOfferForm(prefix="offer")
    rejection_form = RejectionForm(prefix="reject")

    # Pre-fill offer defaults from product
    if app.product and not offer:
        offer_form = LoanOfferForm(prefix="offer", initial={
            "offered_amount": app.requested_amount,
            "interest_rate_percent": app.product.interest_rate_percent,
            "period_months": app.requested_period_months,
        })
    # Pre-fill max offer from inspection appraised value + LTV
    if inspection and app.product and not offer:
        max_offer = (inspection.appraised_value_zmw * app.product.loan_to_value_ratio)
        offer_form = LoanOfferForm(prefix="offer", initial={
            "offered_amount": min(app.requested_amount, max_offer),
            "interest_rate_percent": app.product.interest_rate_percent,
            "period_months": app.requested_period_months,
        })

    return render(request, "loans/officer/application_detail.html", {
        "app": app,
        "collateral": collateral,
        "inspection": inspection,
        "offer": offer,
        "agreement": agreement,
        "inspection_form": inspection_form,
        "offer_form": offer_form,
        "rejection_form": rejection_form,
    })


@staff_required
@require_http_methods(["POST"])
def record_inspection(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk)
    collateral = app.collateral_items.first()
    if not collateral:
        messages.error(request, "No collateral found for this application.")
        return redirect("loans:officer_application_detail", pk=pk)

    form = InspectionForm(request.POST, prefix="insp")
    if form.is_valid():
        from django.utils import timezone as tz
        insp, created = CollateralInspection.objects.get_or_create(collateral=collateral)
        insp.inspector = request.user
        insp.inspected_at = tz.now()
        insp.appraised_value_zmw = form.cleaned_data["appraised_value_zmw"]
        insp.condition = form.cleaned_data["condition"]
        insp.custody_type = form.cleaned_data["custody_type"]
        insp.storage_location = form.cleaned_data["storage_location"]
        insp.handover_date = form.cleaned_data.get("handover_date")
        insp.notes = form.cleaned_data["notes"]
        insp.save()

        mark_inspected(app, request.user, request=request)
        messages.success(request, "Inspection recorded. You can now make an offer.")
    else:
        messages.error(request, "Please correct the inspection form errors.")

    return redirect("loans:officer_application_detail", pk=pk)


@staff_required
@require_http_methods(["POST"])
def make_offer(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk)

    if app.status not in (LoanApplication.INSPECTED,):
        messages.error(request, "Application must be inspected before making an offer.")
        return redirect("loans:officer_application_detail", pk=pk)

    form = LoanOfferForm(request.POST, prefix="offer")
    if form.is_valid():
        try:
            create_offer(
                application=app,
                officer=request.user,
                offered_amount=form.cleaned_data["offered_amount"],
                period_weeks=form.cleaned_data["period_months"],
                interest_rate_percent=form.cleaned_data["interest_rate_percent"],
                notes=form.cleaned_data["notes"],
                request=request,
            )
            messages.success(request, "Offer sent to borrower.")
        except Exception as e:
            messages.error(request, f"Error creating offer: {e}")
    else:
        messages.error(request, "Please correct the offer form errors.")

    return redirect("loans:officer_application_detail", pk=pk)


@staff_required
@require_http_methods(["POST"])
def reject_loan(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk)
    form = RejectionForm(request.POST, prefix="reject")
    if form.is_valid():
        reject_application(app, request.user, form.cleaned_data["reason"], request=request)
        messages.warning(request, f"Application #{pk} has been rejected.")
        return redirect("loans:officer_application_list")
    messages.error(request, "A rejection reason is required.")
    return redirect("loans:officer_application_detail", pk=pk)


@staff_required
@require_http_methods(["POST"])
def disburse_loan(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk)
    if app.status != LoanApplication.SIGNED:
        messages.error(request, "Agreement must be signed before disbursement.")
        return redirect("loans:officer_application_detail", pk=pk)
    record_disbursement(app, request.user, request=request)
    messages.success(request, f"Loan #{pk} marked as disbursed.")
    return redirect("loans:officer_application_detail", pk=pk)


@staff_required
@require_http_methods(["POST"])
def set_yango_cost(request, pk):
    """
    Officer records the actual Yango fare paid by SPF.
    Adds the cost to the loan offer total.
    """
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

    # Add to offer total if offer exists
    offer = getattr(app, "offer", None)
    if offer:
        offer.total_repayable = offer.total_repayable + cost
        offer.monthly_payment = offer.total_repayable  # single repayment
        offer.notes = (offer.notes or "") + f"\nYango delivery fee ZMW {cost} added by {request.user.full_name}."
        offer.save(update_fields=["total_repayable", "monthly_payment", "notes"])

    from apps.audit.utils import log_action
    log_action(
        action="collateral.yango_cost_added",
        actor=request.user,
        target=collateral,
        after={"yango_cost": str(cost)},
        request=request,
    )

    from apps.accounts.sms import send_sms
    send_sms(
        phone=app.borrower.phone or "",
        message=f"Secure Path Finance: A Yango delivery fee of ZMW {cost} has been "
                f"added to your loan #{app.pk}. "
                f"Updated total repayable: ZMW {offer.total_repayable if offer else 'N/A'}. "
                f"Log in for details.",
    )

    messages.success(request, f"Yango fare of ZMW {cost} added to loan #{pk}.")
    return redirect("loans:officer_application_detail", pk=pk)


# ===========================================================================
# BORROWER PROFILES (staff / admin)
# ===========================================================================

#: Loan states where the borrower has actually received money.
_DISBURSED_STATES = {
    LoanApplication.DISBURSED,
    LoanApplication.REPAYING,
    LoanApplication.CLOSED,
    LoanApplication.DEFAULTED,
}

#: Loan states that still count as a live exposure.
_ACTIVE_STATES = {
    LoanApplication.SIGNED,
    LoanApplication.DISBURSED,
    LoanApplication.REPAYING,
    LoanApplication.DEFAULTED,
}


def _borrower_snapshot(borrower):
    """Aggregate a borrower's loans, outstanding balance and collateral."""
    applications = (
        LoanApplication.objects
        .filter(borrower=borrower)
        .select_related("product", "offer")
        .prefetch_related("collateral_items__inspection")
        .order_by("-applied_at")
    )

    total_borrowed = Decimal("0")
    outstanding = Decimal("0")
    active_loans = 0
    overdue_installments = 0
    collateral_items = []

    for app in applications:
        offer = getattr(app, "offer", None)
        if app.status in _DISBURSED_STATES:
            total_borrowed += offer.offered_amount if offer else app.requested_amount
        if app.status in _ACTIVE_STATES:
            active_loans += 1

        schedule = getattr(app, "repayment_schedule", None)
        if schedule:
            outstanding += Decimal(schedule.total_outstanding or 0)
            overdue_installments += schedule.overdue_count

        collateral_items.extend(app.collateral_items.all())

    return {
        "applications": applications,
        "collateral_items": collateral_items,
        "loan_count": len(applications),
        "active_loans": active_loans,
        "total_borrowed": total_borrowed,
        "outstanding": outstanding,
        "overdue_installments": overdue_installments,
        "collateral_count": len(collateral_items),
        "collateral_value": sum(
            (item.estimated_value_zmw for item in collateral_items), Decimal("0")
        ),
    }


@staff_required
def borrower_list(request):
    """Directory of every borrower with a quick view of their exposure."""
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
    """Full borrower profile: identity, loans, outstanding balance and collateral."""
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
            "overdue_installments": snapshot["overdue_installments"],
            "collateral_count": snapshot["collateral_count"],
            "collateral_value": snapshot["collateral_value"],
        },
    })
