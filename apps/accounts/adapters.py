"""
django-allauth adapters.

SocialAccountAdapter: called when a user logs in via Google.
  - If a User with that email already exists, links the social account to it.
  - Otherwise creates a new User with role=borrower and no phone yet.
  - After login, if phone is missing, redirects to complete-profile.

AccountAdapter: overrides the default login redirect so our LOGIN_REDIRECT_URL
  setting is used instead of allauth's default /accounts/profile/.
"""

from django.conf import settings
from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter


class AccountAdapter(DefaultAccountAdapter):
    def get_login_redirect_url(self, request):
        return settings.LOGIN_REDIRECT_URL


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request, sociallogin):
        """
        Called after OAuth success but before the user is logged in.
        Links the Google account to an existing User if the email matches.
        """
        from apps.accounts.models import User

        email = sociallogin.account.extra_data.get("email", "").lower().strip()
        if not email:
            return

        try:
            existing = User.objects.get(email=email)
            # Connect this Google account to the existing user
            if not sociallogin.is_existing:
                sociallogin.connect(request, existing)
        except User.DoesNotExist:
            pass

    def save_user(self, request, sociallogin, form=None):
        """
        Create a new User from Google profile data.
        Sets full_name from Google display name; phone left blank until
        the user completes their profile.
        """
        user = super().save_user(request, sociallogin, form)
        data = sociallogin.account.extra_data

        if not user.full_name:
            user.full_name = data.get("name", "").strip()

        # Mark email as verified since Google confirmed it
        user.is_phone_verified = False   # still needs phone
        user.save(update_fields=["full_name", "is_phone_verified"])
        return user

    def get_connect_redirect_url(self, request, socialaccount):
        return settings.LOGIN_REDIRECT_URL
