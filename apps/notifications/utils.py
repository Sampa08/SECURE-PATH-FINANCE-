from .models import Notification


def notify(user, type, title, body):
    """Create an in-app notification for a user."""
    return Notification.objects.create(
        user=user,
        type=type,
        title=title,
        body=body,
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


def notify_loan_eligible(borrower, closed_count):
    """Notify a loyal borrower that they are eligible for a new loan."""
    notify(
        user=borrower,
        type=Notification.LOAN_ELIGIBLE,
        title="You're eligible for a new loan! 🎉",
        body=(
            f"Congratulations {borrower.full_name.split()[0]}! "
            f"Based on your excellent repayment history across {closed_count} loan(s), "
            f"you are pre-qualified for a new loan. "
            f"Log in and apply today — your application will be fast-tracked."
        ),
    )
