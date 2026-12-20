from django.urls import path
from . import views

app_name = "repayments"

urlpatterns = [
    path("",                        views.my_repayments,   name="my_repayments"),
    path("<int:loan_pk>/",          views.schedule_detail, name="schedule_detail"),
    path("<int:loan_pk>/pay/",      views.upload_payment,  name="upload_payment"),
]
