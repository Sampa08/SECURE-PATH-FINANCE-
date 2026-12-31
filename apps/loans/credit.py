"""
Secure Path Finance — Credit limit calculator.

Rules:
  - Start at ZMW 500 (new borrower)
  - Every 4 consecutive on-time repayments → limit increases by ZMW 300
    500 → 800 → 1,100 → 1,400 → ... (no hard ceiling)
  - Any late or defaulted loan → limit resets to ZMW 500
  - "On time" means the loan was CLOSED with no OVERDUE installments
  - "Consecutive" means the streak is broken the moment one loan has
    any overdue installment or ends in DEFAULTED status

Tier label examples:
  Tier 0 (0 consecutive):  ZMW 500   — New / reset borrower
  Tier 1 (4 consecutive):  ZMW 800
  Tier 2 (8 consecutive):  ZMW 1,100
  Tier 3 (12 consecutive): ZMW 1,400
  ...
"""
from decimal import Decimal
from apps.loans.models import LoanApplication
from apps.repayments.models import Installment


BASE_LIMIT     = Decimal("500")
STEP           = Decimal("300")
LOANS_PER_TIER = 4           # number of clean loans needed per tier increase


def _loan_was_clean(app):
    """Return True if the loan closed without any overdue installments."""
    if app.status == LoanApplication.DEFAULTED:
        return False
    if app.status != LoanApplication.CLOSED:
        return False
    has_overdue = Installment.objects.filter(
        schedule__application=app,
        status=Installment.OVERDUE,
    ).exists()
    return not has_overdue


def get_credit_info(borrower):
    """
    Return a dict with:
      max_loan      — current credit limit (Decimal)
      tier          — tier number (0 = base)
      streak        — consecutive clean loans in current tier
      next_at       — clean loans needed to reach next tier
      tier_label    — human-readable label
    """
    # All closed or defaulted loans, oldest first
    past_loans = LoanApplication.objects.filter(
        borrower=borrower,
        status__in=[LoanApplication.CLOSED, LoanApplication.DEFAULTED],
    ).order_by("applied_at")

    # Walk through loans building a consecutive clean streak
    # Reset streak whenever a bad loan appears
    consecutive = 0
    for loan in past_loans:
        if _loan_was_clean(loan):
            consecutive += 1
        else:
            consecutive = 0   # reset — streak broken

    tier     = consecutive // LOANS_PER_TIER
    streak   = consecutive % LOANS_PER_TIER   # clean loans in current tier
    max_loan = BASE_LIMIT + (tier * STEP)
    next_at  = LOANS_PER_TIER - streak        # loans needed for next tier

    if consecutive == 0:
        tier_label = f"New borrower — max ZMW {max_loan:,.0f}"
    else:
        tier_label = (
            f"Tier {tier} — {consecutive} consecutive on-time repayment{'s' if consecutive != 1 else ''} "
            f"— max ZMW {max_loan:,.0f}"
        )

    return {
        "max_loan":    max_loan,
        "tier":        tier,
        "consecutive": consecutive,
        "streak":      streak,
        "next_at":     next_at,
        "tier_label":  tier_label,
    }
