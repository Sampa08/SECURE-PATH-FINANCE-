from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from apps.accounts.models import User


@login_required
def home(request):
    user = request.user

    if user.role == User.MANAGER:
        return _manager_dashboard(request)
    if user.role in (User.STAFF, User.ADMIN):
        return _staff_dashboard(request)
    return _borrower_dashboard(request)


def _manager_dashboard(request):
    from decimal import Decimal
    from apps.loans.models import LoanApplication
    from apps.expenses.models import Expense

    # Loan totals
    disbursed = LoanApplication.objects.filter(
        status__in=[LoanApplication.DISBURSED, LoanApplication.REPAYING,
                    LoanApplication.CLOSED, LoanApplication.DEFAULTED]
    )
    total_disbursed = sum(
        (a.approved_amount or a.requested_amount) for a in disbursed
    )

    # Interest earned — from closed/repaid loans
    total_interest = Decimal("0")
    for a in disbursed.filter(status__in=[LoanApplication.CLOSED]):
        if a.total_repayable and a.approved_amount:
            total_interest += a.total_repayable - a.approved_amount

    # Active loans
    active_loans = LoanApplication.objects.filter(
        status__in=[LoanApplication.DISBURSED, LoanApplication.REPAYING]
    ).count()

    # Expenses
    expenses = Expense.objects.all()
    total_expenses = sum(e.amount for e in expenses)

    # Recent loans
    recent_loans = (
        LoanApplication.objects
        .select_related("borrower")
        .order_by("-applied_at")[:8]
    )

    context = {
        "total_disbursed":  total_disbursed,
        "total_interest":   total_interest,
        "total_expenses":   total_expenses,
        "active_loans":     active_loans,
        "recent_loans":     recent_loans,
        "recent_expenses":  expenses[:5],
    }
    return render(request, "dashboard/manager_home.html", context)


def _staff_dashboard(request):
    total_borrowers = User.objects.filter(role=User.BORROWER).count()

    from apps.loans.models import LoanApplication
    pending_applications = LoanApplication.objects.filter(status=LoanApplication.APPLIED).count()
    active_loans = LoanApplication.objects.filter(
        status__in=[LoanApplication.DISBURSED, LoanApplication.REPAYING]
    ).count()
    recent_applications = (
        LoanApplication.objects.filter(status=LoanApplication.APPLIED)
        .select_related("borrower").order_by("-applied_at")[:5]
    )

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
