"""
Loan business logic — simplified workflow.

Flow:
  applied → (approved | rejected) → disbursed → closed

Flat-rate interest on principal, single lump-sum repayment.
  1 week  = 15%
  2 weeks = 20%
  3 weeks = 25%
  4 weeks = 30%
"""

from decimal import Decimal, ROUND_HALF_UP
from apps.audit.utils import log_action
from apps.accounts.sms import send_sms
from apps.notifications.utils import (
    notify_loan_applied, notify_loan_approved,
    notify_loan_rejected, notify_loan_disbursed,
    notify_staff_new_application,
)
from .models import LoanApplication

PERIOD_RATES = {
    1: Decimal("15"),
    2: Decimal("20"),
    3: Decimal("25"),
    4: Decimal("30"),
}


def get_rate_for_period(weeks: int) -> Decimal:
    return PERIOD_RATES.get(int(weeks), Decimal("30"))


def calculate_totals(principal: Decimal, weeks: int, rate: Decimal = None) -> dict:
    """Return interest, total_repayable for a flat-rate loan."""
    if rate is None:
        rate = get_rate_for_period(weeks)
    interest = (principal * rate / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return {
        "rate": rate,
        "interest": interest,
        "total_repayable": principal + interest,
    }


# ---------------------------------------------------------------------------
# Lifecycle functions
# ---------------------------------------------------------------------------

def submit_application(borrower, product, requested_amount, requested_period_months,
                       purpose="", request=None):
    """Create a new loan application and notify borrower."""
    app = LoanApplication.objects.create(
        borrower=borrower,
        product=product,
        requested_amount=requested_amount,
        requested_period_months=requested_period_months,
        purpose=purpose,
        status=LoanApplication.APPLIED,
    )
    log_action(
        action="loan.applied",
        actor=borrower,
        target=app,
        after={"status": LoanApplication.APPLIED, "amount": str(requested_amount)},
        request=request,
    )
    send_sms(
        phone=borrower.phone or "",
        message=(
            f"Secure Path Finance: Your loan application #{app.pk} for "
            f"ZMW {requested_amount:,.2f} has been received. "
            f"We will review it and notify you shortly."
        ),
    )
    notify_loan_applied(app)
    notify_staff_new_application(app)
    return app


def approve_application(application, officer, approved_amount, period_weeks,
                        interest_rate_percent=None, notes="", request=None):
    """
    Officer approves an application.
    Stores the approved terms on the application and notifies the borrower by SMS.
    """
    weeks = int(period_weeks)
    totals = calculate_totals(
        Decimal(str(approved_amount)),
        weeks,
        rate=Decimal(str(interest_rate_percent)) if interest_rate_percent else None,
    )

    before = {"status": application.status}
    application.status = LoanApplication.APPROVED
    application.loan_officer = officer
    application.approved_amount = approved_amount
    application.approved_period_weeks = weeks
    application.interest_rate_percent = totals["rate"]
    application.total_repayable = totals["total_repayable"]
    application.save(update_fields=[
        "status", "loan_officer", "approved_amount", "approved_period_weeks",
        "interest_rate_percent", "total_repayable", "updated_at",
    ])

    log_action(
        action="loan.approved",
        actor=officer,
        target=application,
        before=before,
        after={
            "status": LoanApplication.APPROVED,
            "approved_amount": str(approved_amount),
            "weeks": weeks,
            "rate": str(totals["rate"]),
            "total_repayable": str(totals["total_repayable"]),
            "notes": notes,
        },
        request=request,
    )

    send_sms(
        phone=application.borrower.phone or "",
        message=(
            f"Secure Path Finance: Congratulations! Your loan application #{application.pk} "
            f"has been APPROVED for ZMW {approved_amount:,.2f} over {weeks} week(s). "
            f"Total repayable: ZMW {totals['total_repayable']:,.2f}. "
            f"Our team will contact you to arrange disbursement."
            + (f" Note: {notes}" if notes else "")
        ),
    )
    notify_loan_approved(application)
    return application


def reject_application(application, officer, reason, notes="", request=None):
    """Reject an application and notify the borrower by SMS."""
    full_reason = f"{reason}. {notes}" if notes else reason

    before = {"status": application.status}
    application.status = LoanApplication.REJECTED
    application.rejection_reason = full_reason
    application.save(update_fields=["status", "rejection_reason", "updated_at"])

    log_action(
        action="loan.rejected",
        actor=officer,
        target=application,
        before=before,
        after={"status": LoanApplication.REJECTED, "reason": full_reason},
        request=request,
    )
    send_sms(
        phone=application.borrower.phone or "",
        message=(
            f"Secure Path Finance: Unfortunately your loan application #{application.pk} "
            f"has been declined. Reason: {full_reason}. "
            f"Contact us for more information."
        ),
    )
    notify_loan_rejected(application)


def record_disbursement(application, officer, request=None):
    """Record that funds have been sent to the borrower."""
    before = {"status": application.status}
    application.status = LoanApplication.DISBURSED
    application.save(update_fields=["status", "updated_at"])

    log_action(
        action="loan.disbursed",
        actor=officer,
        target=application,
        before=before,
        after={"status": LoanApplication.DISBURSED},
        request=request,
    )
    send_sms(
        phone=application.borrower.phone or "",
        message=(
            f"Secure Path Finance: Your loan of ZMW {application.approved_amount:,.2f} "
            f"has been disbursed. Total repayable: ZMW {application.total_repayable:,.2f} "
            f"within {application.approved_period_weeks} week(s). "
            f"Please repay on time to avoid penalties."
        ),
    )
    notify_loan_disbursed(application)
