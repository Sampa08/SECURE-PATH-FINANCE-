from django.contrib import admin
from .models import LoanProduct, LoanApplication, LoanOffer, LoanAgreement


@admin.register(LoanProduct)
class LoanProductAdmin(admin.ModelAdmin):
    list_display = ("name", "min_amount", "max_amount", "interest_rate_percent",
                    "loan_to_value_ratio", "is_active")
    list_editable = ("interest_rate_percent", "loan_to_value_ratio", "is_active")


@admin.register(LoanApplication)
class LoanApplicationAdmin(admin.ModelAdmin):
    list_display = ("pk", "borrower", "requested_amount", "status", "applied_at")
    list_filter = ("status",)
    search_fields = ("borrower__email", "borrower__full_name")


@admin.register(LoanOffer)
class LoanOfferAdmin(admin.ModelAdmin):
    list_display = ("application", "offered_amount", "monthly_payment",
                    "period_months", "borrower_response")


@admin.register(LoanAgreement)
class LoanAgreementAdmin(admin.ModelAdmin):
    list_display = ("application", "signed_by_borrower", "signed_at")
