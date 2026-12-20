from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from apps.accounts.models import User


@login_required
def home(request):
    user = request.user

    if user.role in (User.STAFF, User.ADMIN):
        return _staff_dashboard(request)
    return _borrower_dashboard(request)


def _staff_dashboard(request):
    total_borrowers = User.objects.filter(role=User.BORROWER).count()

    # Loan stats
    from apps.loans.models import LoanApplication
    pending_applications = LoanApplication.objects.filter(status=LoanApplication.APPLIED).count()
    active_loans = LoanApplication.objects.filter(
        status__in=[LoanApplication.DISBURSED, LoanApplication.REPAYING]
    ).count()
    recent_applications = (
        LoanApplication.objects.filter(status=LoanApplication.APPLIED)
        .select_related("borrower").order_by("-applied_at")[:5]
    )

    # Overdue installments
    overdue_count = 0
    try:
        from apps.repayments.models import Installment
        from apps.repayments.services import flag_overdue_installments
        flag_overdue_installments()
        overdue_count = Installment.objects.filter(status=Installment.OVERDUE).count()
    except Exception:
        pass

    context = {
        "total_borrowers": total_borrowers,
        "pending_applications": pending_applications,
        "active_loans": active_loans,
        "recent_applications": recent_applications,
        "overdue_count": overdue_count,
    }
    return render(request, "dashboard/staff_home.html", context)


def _borrower_dashboard(request):
    return render(request, "dashboard/borrower_home.html")
