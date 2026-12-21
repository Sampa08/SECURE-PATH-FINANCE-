from .models import User


class EmailBackend:
    """Kept for staff/admin who still use email + password via Django admin."""

    def authenticate(self, request, email=None, password=None, **kwargs):
        if not email or not password:
            return None
        try:
            user = User.objects.get(email=email.lower().strip())
        except User.DoesNotExist:
            return None
        if user.check_password(password) and user.is_active:
            return user
        return None

    def get_user(self, user_id):
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None


class PhoneOTPBackend:
    """
    Authenticate a user purely by their phone number.
    OTP verification is done in the view before calling auth.login();
    this backend just looks up the user so Django can log them in.
    """

    def authenticate(self, request, phone=None, **kwargs):
        if not phone:
            return None
        try:
            user = User.objects.get(phone=phone)
        except User.DoesNotExist:
            return None
        if user.is_active:
            return user
        return None

    def get_user(self, user_id):
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None
