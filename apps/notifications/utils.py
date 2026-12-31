from .models import Notification


def notify(user, type, title, body):
    """Create an in-app notification for a user."""
    return Notification.objects.create(
        user=user,
        type=type,
        title=title,
        body=body,
    )


def notify_staff_new_application(application):
    """Notify all admins, managers and loan officers of a new loan application."""
    from apps.accounts.models import User
    staff = User.objects.filter(
        role__in=[User.STAFF, User.ADMIN, User.MANAGER],
        is_active=True,
    )
    for member in staff:
        notify(
            user=member,
            type=Notification.LOAN_APPLIED,
            title=f"New loan application #{application.pk}",
            body=(
                f"{application.borrower.full_name} has applied for a loan of "
                f"ZMW {application.requested_amount:,.2f} for {application.requested_period_months} week(s). "
                f"Please review and process the application."
            ),
        )


def notify_loan_applied(application):
    notify(
        user=application.borrower,
        type=Notification.LOAN_APPLIED,
        title="Application Received",
        body=(
            f"Your loan application #{application.pk} for "
            f"ZMW {application.requested_amount:,.2f} has been received. "
            f"We will review it and get back to you shortly."
        ),
    )


def notify_loan_approved(application):
    notify(
        user=application.borrower,
        type=Notification.LOAN_APPROVED,
        title="Your Loan Has Been Approved! 🎉",
        body=(
            f"Great news! Your loan application #{application.pk} has been approved for "
            f"ZMW {application.approved_amount:,.2f} over {application.approved_period_weeks} week(s). "
            f"Total repayable: ZMW {application.total_repayable:,.2f}. "
            f"Our team will contact you to arrange disbursement."
        ),
    )


def notify_loan_rejected(application):
    notify(
        user=application.borrower,
        type=Notification.LOAN_REJECTED,
        title="Loan Application Declined",
        body=(
            f"Unfortunately your loan application #{application.pk} has been declined. "
            f"Reason: {application.rejection_reason}. "
            f"Please contact us for more information."
        ),
    )


def notify_loan_disbursed(application):
    notify(
        user=application.borrower,
        type=Notification.LOAN_DISBURSED,
        title="Loan Funds Disbursed",
        body=(
            f"Your loan of ZMW {application.approved_amount:,.2f} has been disbursed. "
            f"Please repay ZMW {application.total_repayable:,.2f} within "
            f"{application.approved_period_weeks} week(s)."
        ),
    )


def notify_loan_eligible(borrower, consecutive_count):
    """Notify a borrower that their credit limit has increased."""
    from apps.loans.credit import get_credit_info
    credit = get_credit_info(borrower)
    new_limit = credit["max_loan"]
    notify(
        user=borrower,
        type=Notification.LOAN_ELIGIBLE,
        title=f"Your credit limit is now ZMW {new_limit:,.0f}! 🎉",
        body=(
            f"Congratulations {borrower.full_name.split()[0]}! "
            f"You have made {consecutive_count} consecutive on-time repayment{'s' if consecutive_count != 1 else ''}. "
            f"Your credit limit has increased to ZMW {new_limit:,.0f}. "
            f"Log in and apply for your next loan today."
        ),
    )
