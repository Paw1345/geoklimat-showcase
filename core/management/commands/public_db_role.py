import os

from django.core.management.base import BaseCommand, CommandError

from core import public_db


class Command(BaseCommand):
    help = "Show (default) or apply the read-only database role of the public server."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        for statement in public_db.statements():
            self.stdout.write(statement + ";")
        if not options["apply"]:
            self.stdout.write("Dry run; nothing changed. Use --apply.")
            return
        try:
            created = public_db.apply(os.environ.get("POSTGRES_PUBLIC_PASSWORD") or None)
        except ValueError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"Role {public_db.ROLE} {'created' if created else 'updated'}.")
