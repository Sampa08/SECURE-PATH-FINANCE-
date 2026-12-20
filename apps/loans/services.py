"""
Loan business logic.
Periods are in weeks (1–4). Interest is a flat rate applied once to the principal.
  1 week  = 15%
  2 weeks = 20%
  3 weeks = 25%
  4 weeks = 30%
"""

from decimal import Decimal, ROUND_HALF_UP
from django.utils import timezone
from apps.audit.utils import log_action
from apps.accounts.sms import send_sms
from .models import LoanApplication, LoanOffer, LoanAgreement

# Period (weeks) → flat interest rate
PERIOD_RATES = {
    1: Decimal("15"),
    2: Decimal("20"),
    3: Decimal("25"),
    4: Decimal("30"),
}


def get_rate_for_period(weeks: int) -> Decimal:
    return PERIOD_RATES.get(int(weeks), Decimal("30"))


def calculate_offer_totals(principal: Decimal, weeks: int):
    """
    Flat-rate calculation:
      interest = principal × rate / 100
      total    = principal + interest
      (single lump-sum repayment at end of period)
    Returns (interest_amount, total_repayable).
    """
    rate = get_rate_for_period(weeks)
    interest = (principal * rate / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    total = principal + interest
    return interest, total


# ---------------------------------------------------------------------------
# Application lifecycle
# ---------------------------------------------------------------------------

def submit_application(borrower, product, requested_amount, requested_period_months,
                        purpose="", request=None):
    """Create a new loan application."""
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
        message=f"Secure Path Finance: Your loan application #{app.pk} for "
                f"ZMW {requested_amount:,.2f} has been received. "
                f"We will review it shortly.",
    )
    return app


def mark_inspected(application, officer, request=None):
    """Move application to Inspected after physical collateral inspection."""
    before = {"status": application.status}
    application.status = LoanApplication.INSPECTED
    application.loan_officer = officer
    application.save(update_fields=["status", "loan_officer", "updated_at"])
    log_action(
        action="loan.inspected",
        actor=officer,
        target=application,
        before=before,
        after={"status": LoanApplication.INSPECTED},
        request=request,
    )


def reject_application(application, officer, reason, request=None):
    """Reject an application at any pre-disbursement stage."""
    before = {"status": application.status}
    application.status = LoanApplication.REJECTED
    application.rejection_reason = reason
    application.save(update_fields=["status", "rejection_reason", "updated_at"])
    log_action(
        action="loan.rejected",
        actor=officer,
        target=application,
        before=before,
        after={"status": LoanApplication.REJECTED, "reason": reason},
        request=request,
    )
    send_sms(
        phone=application.borrower.phone or "",
        message=f"Secure Path Finance: Your loan application #{application.pk} "
                f"has been declined. Reason: {reason}. "
                f"Contact us for more information.",
    )


def create_offer(application, officer, offered_amount, period_weeks,
                 interest_rate_percent=None, notes="", request=None):
    """
    Create a loan offer. Interest is flat-rate, single repayment.
    period_weeks: 1 / 2 / 3 / 4
    """
    weeks = int(period_weeks)
    rate  = interest_rate_percent if interest_rate_percent else get_rate_for_period(weeks)
    interest, total = calculate_offer_totals(Decimal(str(offered_amount)), weeks)

    offer = LoanOffer.objects.create(
        application=application,
        offered_amount=offered_amount,
        interest_rate_percent=rate,
        period_months=weeks,          # stores weeks in the existing field
        monthly_payment=total,        # full repayment amount (single payment)
        total_repayable=total,
        created_by=officer,
        notes=notes,
    )
    application.status = LoanApplication.OFFER_MADE
    application.save(update_fields=["status", "updated_at"])

    log_action(
        action="loan.offer_made", actor=officer, target=application,
        after={"offered_amount": str(offered_amount), "weeks": weeks,
               "rate": str(rate), "total": str(total)},
        request=request,
    )
    send_sms(
        phone=application.borrower.phone or "",
        message=f"Secure Path Finance: A loan offer of ZMW {offered_amount:,.2f} "
                f"for {weeks} week(s) at {rate}% has been made for application "
                f"#{application.pk}. Total repayable: ZMW {total:,.2f}. "
                f"Log in to accept or decline.",
    )
    return offer


def borrower_respond_to_offer(offer, response, request=None):
    """Borrower accepts or declines the offer."""
    offer.borrower_response = response
    offer.responded_at = timezone.now()
    offer.save(update_fields=["borrower_response", "responded_at"])

    if response == LoanOffer.ACCEPTED:
        offer.application.status = LoanApplication.SIGNED
        offer.application.save(update_fields=["status", "updated_at"])
        # Create blank agreement record
        LoanAgreement.objects.get_or_create(application=offer.application)
        log_action(
            action="loan.offer_accepted",
            actor=offer.application.borrower,
            target=offer.application,
            request=request,
        )
        send_sms(
            phone=offer.application.borrower.phone or "",
            message=f"Secure Path Finance: You have accepted the loan offer "
                    f"for application #{offer.application_id}. "
                    f"Please visit our office to sign the agreement.",
        )
    else:
        offer.application.status = LoanApplication.REJECTED
        offer.application.rejection_reason = "Borrower declined the offer."
        offer.application.save(update_fields=["status", "rejection_reason", "updated_at"])
        log_action(
            action="loan.offer_declined",
            actor=offer.application.borrower,
            target=offer.application,
            request=request,
        )


def record_disbursement(application, officer, request=None):
    """Record that money has been disbursed to the borrower."""
    before = {"status": application.status}
    application.status = LoanApplication.DISBURSED
    application.save(update_fields=["status", "updated_at"])

    # Auto-generate repayment schedule
    from apps.repayments.services import generate_schedule
    generate_schedule(application)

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
        message=f"Secure Path Finance: Your loan of ZMW "
                f"{application.offer.offered_amount:,.2f} has been disbursed. "
                f"Your first repayment is due in one month.",
    )
