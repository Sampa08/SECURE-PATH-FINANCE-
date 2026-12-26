from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods
from apps.accounts.decorators import manager_required
from .models import Expense
from .forms import ExpenseForm


@manager_required
def expense_list(request):
    expenses = Expense.objects.select_related("recorded_by").all()
    total = sum(e.amount for e in expenses)
    return render(request, "expenses/expense_list.html", {
        "expenses": expenses,
        "total": total,
    })


@manager_required
@require_http_methods(["GET", "POST"])
def add_expense(request):
    form = ExpenseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        expense = form.save(commit=False)
        expense.recorded_by = request.user
        expense.save()
        messages.success(request, f"Expense of ZMW {expense.amount} recorded.")
        return redirect("expenses:expense_list")
    return render(request, "expenses/add_expense.html", {"form": form})


@manager_required
@require_http_methods(["POST"])
def delete_expense(request, pk):
    expense = get_object_or_404(Expense, pk=pk)
    expense.delete()
    messages.warning(request, "Expense removed.")
    return redirect("expenses:expense_list")
