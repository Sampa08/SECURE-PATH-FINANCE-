"""
Management command: notify_eligible_borrowers

Checks all borrowers and:
1. Notifies when they reach a new credit tier (every 4 on-time repayments)
2. Notifies when their limit was reset due to a late/defaulted loan
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta

from apps.accounts.models import User
from apps.loans.models import LoanApplication
from apps.loans.credit import get_credit_info, BASE_LIMIT
from apps.notifications.models import Notification
from apps.notifications.utils import notify_loan_eligible, notify


NOTIFY_COOLDOWN = 30  # days before re-notifying same tier


class Command(BaseCommand):
    help = "Notify borrowers when their credit limit changes."

    def handle(self, *args, **options):
        borrowers = User.objects.filter(role=User.BORROWER, is_active=True)
        notified = 0
        skipped  = 0

        for borrower in borrowers:
            credit = get_credit_info(borrower)

            # Skip if they have an active loan
            active = LoanApplication.objects.filter(
                borrower=borrower,
                status__in=[
                    LoanApplication.APPLIED,
                    LoanApplication.APPROVED,
                    LoanApplication.DISBURSED,
                    LoanApplication.REPAYING,
                ],
            ).exists()
            if active:
                skipped += 1
                continue

            # Check if they just hit a new tier (streak == 0 means they just crossed a tier boundary)
            just_unlocked = (
                credit["consecutive"] > 0 and
                credit["streak"] == 0
            )

            # Check if they were just reset (consecutive == 0 but had loans before)
            past_loans = LoanApplication.objects.filter(
                borrower=borrower,
                status__in=[LoanApplication.CLOSED, LoanApplication.DEFAULTED],
            ).exists()
            just_reset = credit["consecutive"] == 0 and past_loans

            cutoff = timezone.now() - timedelta(days=NOTIFY_COOLDOWN)

            if just_unlocked:
                # Don't re-notify same tier within cooldown
                recently = Notification.objects.filter(
                    user=borrower,
                    type=Notification.LOAN_ELIGIBLE,
                    created_at__gte=cutoff,
                ).exists()
                if recently:
                    skipped += 1
                    continue

                next_limit = credit["max_loan"]
                notify_loan_eligible(borrower, credit["consecutive"])
                self.stdout.write(self.style.SUCCESS(
                    f"  Tier up: {borrower.full_name} → ZMW {next_limit:,.0f}"
                ))
                notified += 1

            elif just_reset:
                recently = Notification.objects.filter(
                    user=borrower,
                    type=Notification.GENERAL,
                    title__icontains="reset",
                    created_at__gte=cutoff,
                ).exists()
                if recently:
                    skipped += 1
                    continue

                notify(
                    user=borrower,
                    type=Notification.GENERAL,
                    title="Your credit limit has been reset",
                    body=(
                        f"Due to a late or missed repayment, your credit limit has been reset to "
                        f"ZMW {BASE_LIMIT:,.0f}. Repay 4 consecutive loans on time to start "
                        f"building your limit back up."
                    ),
                )
                self.stdout.write(self.style.WARNING(
                    f"  Reset: {borrower.full_name} → ZMW {BASE_LIMIT:,.0f}"
                ))
                notified += 1
            else:
                skipped += 1

        self.stdout.write(self.style.SUCCESS(
            f"\nDone — {notified} notified, {skipped} skipped."
        ))
