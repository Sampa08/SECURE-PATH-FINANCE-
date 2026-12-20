from django.contrib import admin
from .models import RepaymentSchedule, Installment, Payment


@admin.register(RepaymentSchedule)
class RepaymentScheduleAdmin(admin.ModelAdmin):
    list_display = ("application", "total_installments", "generated_at")
    search_fields = ("application__borrower__email",)


@admin.register(Installment)
class InstallmentAdmin(admin.ModelAdmin):
    list_display = ("schedule", "installment_number", "due_date",
                    "total_due_zmw", "status")
    list_filter = ("status",)
    list_editable = ("status",)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("application", "amount_zmw", "payment_date",
                    "payment_method", "is_verified", "recorded_by")
    list_filter = ("is_verified", "payment_method")
    list_editable = ("is_verified",)
