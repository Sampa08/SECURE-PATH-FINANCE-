"""
Management command: seed_accounts

Creates the default admin and loan officer accounts if they don't exist.
If they already exist, ensures the password and role are correctly set.
Safe to run on every deploy.
"""
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model


ACCOUNTS = [
    {
        "email": "admin@spf.com",
        "password": "Admin1234",
        "full_name": "System Admin",
        "role": "admin",
        "is_staff": True,
        "is_superuser": True,
    },
    {
        "email": "officer@spf.com",
        "password": "Officer1234",
        "full_name": "Loan Officer",
        "role": "staff",
        "is_staff": True,
        "is_superuser": False,
    },
    {
        "email": "mwapesampa08@gmail.com",
        "password": "password123",
        "full_name": "Mwape Sampa",
        "role": "manager",
        "is_staff": False,
        "is_superuser": False,
    },
]


class Command(BaseCommand):
    help = "Seeds the default admin and loan officer accounts."

    def handle(self, *args, **options):
        User = get_user_model()

        for account in ACCOUNTS:
            email = account["email"].lower()
            user, created = User.objects.get_or_create(email=email)

            user.full_name     = account["full_name"]
            user.phone         = user.phone or None
            user.role          = account["role"]
            user.is_staff      = account["is_staff"]
            user.is_superuser  = account["is_superuser"]
            user.is_active     = True
            user.set_password(account["password"])
            user.save()

            status = "Created" if created else "Updated"
            self.stdout.write(self.style.SUCCESS(
                f"{status}: {email} ({account['role']})"
            ))
