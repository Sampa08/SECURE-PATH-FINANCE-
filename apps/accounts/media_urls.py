"""
URL pattern for private media file serving.
Included from config/urls.py as: path("media/<path:filepath>", include("apps.accounts.media_urls"))
"""
from django.urls import path
from .views import serve_private_media

urlpatterns = [
    path("<path:filepath>", serve_private_media, name="serve_private_media"),
]
