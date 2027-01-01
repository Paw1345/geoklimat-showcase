from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ingestion.ipcc_reports import CONFIG, FEED_CONFIG, FEED_NOTE, FEED_URL, NOTE, URL
from ingestion.models import RegistryEntry, Source
from ingestion.service import batch_lock


class Command(BaseCommand):
    help = "Configure only unused disabled IPCC report catalogue; dry-run/no HTTP."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument(
            "--feed",
            action="store_true",
            help="Move the reviewed report-card source to the official RSS feed (user decision "
            "2026-12-07); keeps items, history, enablement and approval.",
        )

    def handle(self, *args, **options):
        with batch_lock() as acquired, transaction.atomic():
            if not acquired:
                raise CommandError("Ingestion busy; retry later")
            entry = RegistryEntry.objects.filter(registry_id=215).first()
            source = Source.objects.filter(slug="registry-215").first()
            if (
                not entry
                or not source
                or entry.integration_state != "configured"
                or list(entry.sources.values_list("pk", flat=True)) != [source.pk]
                or list(source.registry_entries.values_list("registry_id", flat=True)) != [215]
            ):
                raise CommandError("Preserving administrator registry linkage/state")
            if options["feed"]:
                return self.switch_to_feed(source, options["apply"])
            if (source.adapter, source.url, source.config) == ("web", URL, CONFIG):
                self.stdout.write("registry-215: unchanged; audit/approval preserved")
                return
            if (
                (source.adapter, source.url, source.config) != ("web", URL, {})
                or source.enabled
                or source.activation_approved
                or source.items.exists()
                or source.runs.exists()
                or source.last_success_at is not None
                or source.failures
                or source.interval_minutes != 1440
                or source.scope
                != (
                    "Lista rozpoznana przez parser lub jawny monitoring tekstu strony. "
                    "Bez pełnego archiwum."
                )
            ):
                raise CommandError("Preserving administrator configuration/history")
            self.stdout.write("registry-215: configure disabled IPCC initial report cards, 1440min")
            if not options["apply"]:
                self.stdout.write("Dry-run; no writes or HTTP")
                return
            source.config, source.scope = CONFIG, NOTE
            source.last_audit, source.audited_at = {}, None
            source.etag = source.last_modified = ""
            source.save(
                update_fields=[
                    "config",
                    "scope",
                    "last_audit",
                    "audited_at",
                    "etag",
                    "last_modified",
                ]
            )

    def switch_to_feed(self, source, apply):
        if (source.adapter, source.url, source.config) == ("feed", FEED_URL, FEED_CONFIG):
            self.stdout.write("registry-215: already on the IPCC feed; no changes")
            return
        if (source.adapter, source.url, source.config) != ("web", URL, CONFIG):
            raise CommandError("Preserving administrator configuration; only the report cards move")
        self.stdout.write(f"registry-215: web {URL} -> feed {FEED_URL}; items and history kept")
        if not apply:
            self.stdout.write("Dry-run; no writes or HTTP")
            return
        source.adapter, source.url, source.config = "feed", FEED_URL, dict(FEED_CONFIG)
        source.scope = FEED_NOTE
        source.last_audit, source.audited_at = {}, None
        source.etag = source.last_modified = ""
        source.failures = 0
        source.save(
            update_fields=[
                "adapter",
                "url",
                "config",
                "scope",
                "last_audit",
                "audited_at",
                "etag",
                "last_modified",
                "failures",
            ]
        )
