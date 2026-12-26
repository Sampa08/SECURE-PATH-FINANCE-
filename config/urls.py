from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

admin.site.site_header = "Secure Path Finance"
admin.site.site_title = "Secure Path Finance Admin"
admin.site.index_title = "System Administration"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls", namespace="accounts")),
    path("dashboard/", include("apps.dashboard.urls", namespace="dashboard")),
    path("loans/", include("apps.loans.urls", namespace="loans")),
    path("collateral/", include("apps.collateral.urls", namespace="collateral")),
    path("repayments/", include("apps.repayments.urls", namespace="repayments")),
    path("notifications/", include("apps.notifications.urls", namespace="notifications")),
    path("expenses/", include("apps.expenses.urls", namespace="expenses")),
    path("media/", include("apps.accounts.media_urls")),
    path("", RedirectView.as_view(pattern_name="dashboard:home", permanent=False)),
]
