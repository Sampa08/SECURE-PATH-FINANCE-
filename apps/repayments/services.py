"""
Repayment schedule generation and payment recording.
Uses the same reducing-balance logic as loans.services.
"""

from decimal import Decimal, ROUND_HALF_UP
from datetime import date
from dateutil.relativedelta import relativedelta

from django.utils import timezone

from apps.audit.utils import log_action
from .models import RepaymentSchedule, Installment, Payment


def generate_schedule(application):
    """
    Build the full repayment schedule for a disbursed loan.
    Called automatically when record_disbursement() is used.
    """
    offer = application.offer
    principal     = offer.offered_amount
    monthly_rate  = offer.interest_rate_percent / Decimal("100")
    n             = offer.period_months
    monthly_pay   = offer.monthly_payment

    schedule, _ = RepaymentSchedule.objects.get_or_create(
        application=application,
        defaults={"total_installments": n},
    )
    # Clear any existing installments (idempotent)
    schedule.installments.all().delete()

    balance = principal
    start   = date.today()

    for i in range(1, n + 1):
        due_date  = start + relativedelta(months=i)
        interest  = (balance * monthly_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # Last installment: pay off remaining balance exactly
        if i == n:
            principal_part = balance
            total_due      = (balance + interest).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            principal_part = (monthly_pay - interest).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            total_due      = monthly_pay

        Installment.objects.create(
            schedule=schedule,
            installment_number=i,
            due_date=due_date,
            principal_zmw=principal_part,
            interest_zmw=interest,
            total_due_zmw=total_due,
            status=Installment.PENDING,
        )
        balance = (balance - principal_part).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return schedule


def flag_overdue_installments():
    """
    Mark all past-due pending installments as OVERDUE.
    Should be run daily (cron / management command).
    """
    today = date.today()
    updated = Installment.objects.filter(
        status=Installment.PENDING,
        due_date__lt=today,
    ).update(status=Installment.OVERDUE)
    return updated


def record_payment(application, installment, amount_zmw, payment_date,
                   payment_method, reference_number="",
                   proof_file=None, actor=None, notes="", request=None):
    """
    Record a payment uploaded by the borrower or entered by an officer.
    Marks the installment as PAID if the amount covers it.
    """
    payment = Payment.objects.create(
        application=application,
        installment=installment,
        amount_zmw=amount_zmw,
        payment_date=payment_date,
        payment_method=payment_method,
        reference_number=reference_number,
        proof_of_payment=proof_file,
        recorded_by=actor,
        notes=notes,
        is_verified=(actor is not None and actor.role != "borrower"),
    )

    # Auto-mark installment paid if payment covers the due amount
    if installment and amount_zmw >= installment.total_due_zmw:
        installment.status = Installment.PAID
        installment.save(update_fields=["status"])

    # Check if all installments paid → close the loan
    schedule = application.repayment_schedule
    if not schedule.installments.exclude(
        status__in=[Installment.PAID, Installment.WAIVED]
    ).exists():
        application.status = "closed"
        application.save(update_fields=["status", "updated_at"])
        log_action(action="loan.closed", actor=actor, target=application, request=request)

    log_action(
        action="repayment.recorded",
        actor=actor,
        target=payment,
        after={"amount": str(amount_zmw), "installment": str(installment.pk if installment else "—")},
        request=request,
    )
    return payment
