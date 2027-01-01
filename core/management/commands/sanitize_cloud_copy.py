from django.core.management.base import BaseCommand, CommandError

from core import cloud_copy


class Command(BaseCommand):
    help = (
        "Check (default) or strip (--apply) account data in a cloud_copy_* database "
        "before it is dumped for the cloud server. Never runs on the working database."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        try:
            cloud_copy.check_is_copy()
        except cloud_copy.NotACopyError as error:
            raise CommandError(str(error)) from error
        if options["apply"]:
            for kind, count in cloud_copy.sanitize().items():
                self.stdout.write(f"{kind}: {count}")
        found = cloud_copy.leftovers()
        if found:
            details = ", ".join(f"{kind}={count}" for kind, count in sorted(found.items()))
            raise CommandError(f"Account data left in {cloud_copy.database_name()}: {details}")
        self.stdout.write(f"{cloud_copy.database_name()} holds no account data.")
