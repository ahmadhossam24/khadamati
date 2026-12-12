from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import transaction
from apps.accounts.models import User
from apps.accounts.phones import normalize_phone
from apps.accounts.roles import assign_role

class Command(BaseCommand):
    help = "Provision a NEW staff account. Existing accounts are never silently elevated."
    def add_arguments(self, parser):
        parser.add_argument("phone_number")
        parser.add_argument("role", choices=["Technician","Support","Manager","Administrator"])
        parser.add_argument("--first-name", default="")
    @transaction.atomic
    def handle(self, *args, **options):
        try:
            phone = normalize_phone(options["phone_number"])
        except ValidationError as exc:
            raise CommandError(str(exc)) from exc
        if User.objects.filter(phone_number=phone).exists():
            raise CommandError("Account already exists; no role change was made.")
        role = options["role"]
        user = User.objects.create_user(phone, first_name=options["first_name"], is_staff=True, is_superuser=role=="Administrator")
        if role != "Administrator":
            assign_role(user, role)
        self.stdout.write(self.style.SUCCESS(f"Created {role} account. Phone verification required at first sign-in."))
