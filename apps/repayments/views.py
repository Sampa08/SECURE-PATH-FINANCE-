from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods

from apps.loans.models import LoanApplication
from .models import RepaymentSchedule, Installment, Payment
from .forms import PaymentUploadForm
from .services import record_payment


@login_required
def my_repayments(request):
    """
    Borrower view: list of all their active repayment schedules
    and a summary of outstanding vs paid.
    """
    # Get all disbursed/repaying/closed loans for this borrower
    applications = (
        LoanApplication.objects
        .filter(
            borrower=request.user,
            status__in=[
                LoanApplication.DISBURSED,
                LoanApplication.REPAYING,
                LoanApplication.CLOSED,
                LoanApplication.DEFAULTED,
            ]
        )
        .select_related("repayment_schedule", "offer")
        .order_by("-applied_at")
    )

    return render(request, "repayments/my_repayments.html", {
        "applications": applications,
    })


@login_required
def schedule_detail(request, loan_pk):
    """Full repayment schedule for one loan."""
    app = get_object_or_404(
        LoanApplication,
        pk=loan_pk,
        borrower=request.user,
    )

    try:
        schedule = app.repayment_schedule
    except RepaymentSchedule.DoesNotExist:
        messages.info(request, "Repayment schedule is not available yet.")
        return redirect("repayments:my_repayments")

    installments = schedule.installments.all()
    payments     = app.payments.select_related("installment").order_by("-payment_date")

    upload_form = PaymentUploadForm()

    return render(request, "repayments/schedule_detail.html", {
        "app": app,
        "schedule": schedule,
        "installments": installments,
        "payments": payments,
        "upload_form": upload_form,
    })


@login_required
@require_http_methods(["POST"])
def upload_payment(request, loan_pk):
    """Borrower uploads proof of payment for an installment."""
    app = get_object_or_404(LoanApplication, pk=loan_pk, borrower=request.user)
    form = PaymentUploadForm(request.POST, request.FILES)

    if form.is_valid():
        d = form.cleaned_data
        installment = get_object_or_404(
            Installment,
            pk=d["installment_id"],
            schedule__application=app,
        )

        if installment.status == Installment.PAID:
            messages.warning(request, "This installment is already marked as paid.")
            return redirect("repayments:schedule_detail", loan_pk=loan_pk)

        record_payment(
            application=app,
            installment=installment,
            amount_zmw=d["amount_zmw"],
            payment_date=d["payment_date"],
            payment_method=d["payment_method"],
            reference_number=d.get("reference_number", ""),
            proof_file=d.get("proof_of_payment"),
            actor=request.user,
            notes=d.get("notes", ""),
            request=request,
        )
        messages.success(
            request,
            f"Payment of ZMW {d['amount_zmw']:,.2f} recorded for "
            f"Installment #{installment.installment_number}. "
            "An officer will verify it shortly."
        )
    else:
        messages.error(request, "Please correct the payment form errors.")

    return redirect("repayments:schedule_detail", loan_pk=loan_pk)
