from django.urls import path
from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("verify-otp/", views.verify_otp_view, name="verify_otp"),
    path("resend-otp/", views.resend_otp, name="resend_otp"),
    path("complete-profile/", views.complete_profile, name="complete_profile"),
    path("submit-nrc/", views.submit_nrc, name="submit_nrc"),
    path("logout/", views.logout_view, name="logout"),
    # NRC review
    path("admin/nrc/", views.nrc_review_list, name="nrc_review_list"),
    path("admin/nrc/<int:pk>/", views.nrc_review_detail, name="nrc_review_detail"),
    # User management
    path("admin/users/", views.admin_user_list, name="admin_user_list"),
    path("admin/users/add-officer/", views.admin_add_officer, name="admin_add_officer"),
    path("admin/users/<int:pk>/remove/", views.admin_remove_officer, name="admin_remove_officer"),
    path("admin/users/<int:pk>/reset-password/", views.admin_reset_password, name="admin_reset_password"),
]
