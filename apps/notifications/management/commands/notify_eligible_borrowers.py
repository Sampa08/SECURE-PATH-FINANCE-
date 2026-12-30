"""
Management command: notify_eligible_borrowers

Checks all borrowers and sends a "you're eligible for a new loan"
notification to those who meet the loyalty criteria:

  1. At least 2 fully closed (repaid) loans
  2. No overdue installments on any previous loan
  3. No active loan right now
  4. Have not received this notification in the last 30 days

Run manually:
    python manage.py notify_eligible_borrowers

Runs automatically via Railway cron (set in railway.toml or cron job).
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta

from apps.accounts.models import User
from apps.loans.models import LoanApplication
from apps.repayments.models import Installment
from apps.notifications.models import Notification
from apps.notifications.utils import notify_loan_eligible


ACTIVE_STATUSES = [
    LoanApplication.APPLIED,
    LoanApplication.APPROVED,
    LoanApplication.DISBURSED,
    LoanApplication.REPAYING,
]

MIN_CLOSED_LOANS   = 2     # Minimum number of fully repaid loans
NOTIFY_COOLDOWN    = 30    # Days before re-notifying


class Command(BaseCommand):
    help = "Notify eligible repeat borrowers that they can apply for a new loan."

    def handle(self, *args, **options):
        borrowers = User.objects.filter(role=User.BORROWER, is_active=True)
        notified  = 0
        skipped   = 0

        for borrower in borrowers:
            loans = LoanApplication.objects.filter(borrower=borrower)

            # Rule 1: No active loan right now
            has_active = loans.filter(status__in=ACTIVE_STATUSES).exists()
            if has_active:
                skipped += 1
                continue

            # Rule 2: At least MIN_CLOSED_LOANS fully closed loans
            closed_loans = loans.filter(status=LoanApplication.CLOSED)
            closed_count = closed_loans.count()
            if closed_count < MIN_CLOSED_LOANS:
                skipped += 1
                continue

            # Rule 3: No overdue installments on any loan
            has_overdue = Installment.objects.filter(
                schedule__application__borrower=borrower,
                status=Installment.OVERDUE,
            ).exists()
            if has_overdue:
                skipped += 1
                continue

            # Rule 4: Haven't been notified in the last NOTIFY_COOLDOWN days
            cutoff = timezone.now() - timedelta(days=NOTIFY_COOLDOWN)
            recently_notified = Notification.objects.filter(
                user=borrower,
                type=Notification.LOAN_ELIGIBLE,
                created_at__gte=cutoff,
            ).exists()
            if recently_notified:
                skipped += 1
                continue

            # All rules passed — send notification
            notify_loan_eligible(borrower, closed_count)
            notified += 1
            self.stdout.write(
                self.style.SUCCESS(f"  Notified: {borrower.full_name} ({closed_count} closed loans)")
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"\nDone — {notified} borrower(s) notified, {skipped} skipped."
            )
        )
