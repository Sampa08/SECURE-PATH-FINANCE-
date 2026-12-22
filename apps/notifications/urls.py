from django.urls import path
from . import views

app_name = "notifications"

urlpatterns = [
    path("feed/",              views.notifications_feed, name="feed"),
    path("<int:pk>/read/",     views.mark_read,          name="mark_read"),
    path("read-all/",          views.mark_all_read,      name="mark_all_read"),
]
