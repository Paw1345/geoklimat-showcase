"""Enable the Marine source on the reviewed partial profile after a fresh partial audit."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from ingestion.marine_audit import marine_partial_audit_valid, marine_policy_hash
from ingestion.marine_history import latest_audit_matches
from ingestion.models import Source
from ingestion.service import batch_lock

PARTIAL_PROFILE = "marine_missing_metadata_v1"


class Command(BaseCommand):
    help = (
        "Enable and approve registry-195 on the partial profile (user decision 2026-12-07). "
        "Requires the newest partial audit of the current profile generation with a complete "
        "scan and at least one valid product. Dry-run by default; no HTTP."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        with batch_lock() as acquired, transaction.atomic():
            if not acquired:
                raise CommandError("Ingestion busy; retry later")
            source = Source.objects.select_for_update().filter(slug="registry-195").first()
            if source is None or not marine_partial_audit_valid(source, lock=True):
                raise CommandError("Source must be disabled and unapproved on the partial profile")
            audit = source.last_audit if isinstance(source.last_audit, dict) else {}
            report = audit.get("marine_report") if isinstance(audit, dict) else None
            if (
                not latest_audit_matches(source)
                or audit.get("policy_hash") != marine_policy_hash(source)
                or audit.get("profile") != PARTIAL_PROFILE
                or audit.get("scan_complete") is not True
                or not isinstance(audit.get("count"), int)
                or audit["count"] < 1
                or not isinstance(report, dict)
            ):
                raise CommandError("Run a fresh partial audit for the current profile first")
            skipped = [issue.get("product_id") for issue in report.get("issues", [])]
            self.stdout.write(
                f"registry-195: enable partial profile; {audit['count']} valid products, "
                f"{len(skipped)} skipped for missing metadata: {', '.join(skipped) or 'none'}"
            )
            if not options["apply"]:
                self.stdout.write("Dry-run; no writes")
                return
            source.enabled = source.activation_approved = True
            source.next_fetch_at = timezone.now()
            source.save(update_fields=["enabled", "activation_approved", "next_fetch_at"])
            self.stdout.write("Applied; the worker collects on its next cycle")
