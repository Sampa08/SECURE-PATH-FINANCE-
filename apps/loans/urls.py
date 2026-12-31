from django.urls import path
from . import views

app_name = "loans"

urlpatterns = [
    # Borrower
    path("apply/",               views.apply_step1,                  name="apply_step1"),
    path("apply/collateral/",    views.apply_step2,                  name="apply_step2"),
    path("my/",                  views.my_applications,              name="my_applications"),
    path("my/<int:pk>/",         views.application_detail_borrower,  name="application_detail_borrower"),

    # Officer
    path("officer/",                     views.officer_application_list,   name="officer_application_list"),
    path("officer/<int:pk>/",            views.officer_application_detail, name="officer_application_detail"),
    path("officer/<int:pk>/approve/",    views.approve_loan,               name="approve_loan"),
    path("officer/<int:pk>/reject/",     views.reject_loan,                name="reject_loan"),
    path("officer/<int:pk>/disburse/",   views.disburse_loan,              name="disburse_loan"),
    path("officer/<int:pk>/yango-cost/",          views.set_yango_cost,             name="set_yango_cost"),
    path("officer/<int:pk>/verify-employer/",     views.verify_employer,            name="verify_employer"),
    path("officer/<int:pk>/salary-deduction/",    views.salary_deduction_letter,    name="salary_deduction_letter"),

    # Borrower profiles (staff)
    path("officer/borrowers/",           views.borrower_list,              name="borrower_list"),
    path("officer/borrowers/<int:pk>/",  views.borrower_profile,           name="borrower_profile"),
]
