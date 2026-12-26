"""
Management command: create_superuser_if_none

Creates a superuser on first deploy if no superuser exists yet.
Credentials are read from environment variables so they never
appear in source code.

Required env vars:
    DJANGO_SUPERUSER_EMAIL     e.g. admin@securepathfinance.zm
    DJANGO_SUPERUSER_PASSWORD  a strong password

Optional:
    DJANGO_SUPERUSER_FULL_NAME  defaults to "System Admin"
    DJANGO_SUPERUSER_PHONE      defaults to blank
"""
import os
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model


class Command(BaseCommand):
    help = "Creates a superuser if none exists (safe to run on every deploy)."

    def handle(self, *args, **options):
        User = get_user_model()

        if User.objects.filter(is_superuser=True).exists():
            self.stdout.write("Superuser already exists — skipping.")
            return

        email    = os.environ.get("DJANGO_SUPERUSER_EMAIL", "").strip()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "").strip()
        name     = os.environ.get("DJANGO_SUPERUSER_FULL_NAME", "System Admin")
        phone    = os.environ.get("DJANGO_SUPERUSER_PHONE", "")

        if not email or not password:
            self.stderr.write(
                "DJANGO_SUPERUSER_EMAIL and DJANGO_SUPERUSER_PASSWORD "
                "must be set to auto-create a superuser."
            )
            return

        user = User(
            email=email.lower(),
            full_name=name,
            phone=phone or None,
            role="admin",
            is_staff=True,
            is_superuser=True,
            is_active=True,
        )
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"Superuser created: {email}"))
