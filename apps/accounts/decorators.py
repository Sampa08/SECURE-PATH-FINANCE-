"""
Role-based access control decorators.
"""
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from .models import User


def staff_required(view_func):
    """Allow staff, admin and manager."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if request.user.role not in (User.STAFF, User.ADMIN, User.MANAGER):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return _wrapped


def admin_required(view_func):
    """Allow admin only."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if request.user.role != User.ADMIN:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return _wrapped


def manager_required(view_func):
    """Allow manager only."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if request.user.role != User.MANAGER:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return _wrapped


def borrower_required(view_func):
    """Allow borrowers only."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if request.user.role != User.BORROWER:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return _wrapped
