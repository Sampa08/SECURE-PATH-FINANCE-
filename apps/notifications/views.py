from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from .models import Notification


@login_required
def notifications_feed(request):
    """Return unread notifications as JSON for the bell icon."""
    notifications = Notification.objects.filter(
        user=request.user, is_read=False
    )[:10]
    return JsonResponse({
        "count": notifications.count(),
        "notifications": [
            {
                "id": n.pk,
                "title": n.title,
                "body": n.body,
                "icon": n.icon,
                "colour": n.colour,
                "created_at": n.created_at.strftime("%d %b %Y, %H:%M"),
            }
            for n in notifications
        ],
    })


@login_required
@require_http_methods(["POST"])
def mark_read(request, pk):
    """Mark a single notification as read."""
    Notification.objects.filter(pk=pk, user=request.user).update(is_read=True)
    return JsonResponse({"ok": True})


@login_required
@require_http_methods(["POST"])
def mark_all_read(request):
    """Mark all notifications as read."""
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return JsonResponse({"ok": True})
