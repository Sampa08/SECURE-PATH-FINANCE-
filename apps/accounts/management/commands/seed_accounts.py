"""
Management command: seed_accounts

Creates the default admin and loan officer accounts if they don't exist.
Safe to run on every deploy — skips accounts that already exist.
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
]


class Command(BaseCommand):
    help = "Seeds the default admin and loan officer accounts."

    def handle(self, *args, **options):
        User = get_user_model()

        for account in ACCOUNTS:
            email = account["email"].lower()
            if User.objects.filter(email=email).exists():
                self.stdout.write(f"Already exists, skipping: {email}")
                continue

            user = User(
                email=email,
                full_name=account["full_name"],
                phone=None,
                role=account["role"],
                is_staff=account["is_staff"],
                is_superuser=account["is_superuser"],
                is_active=True,
            )
            user.set_password(account["password"])
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Created: {email} ({account['role']})"))
