"""Sample rows for Playwright on a throwaway database.

Run only on a separate database; see e2e/README.md for the required guards.
Existing accounts and collected items are never reused or overwritten.
"""

import os
import sys

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.utils import timezone

from ingestion.adapters import Entry
from ingestion.alerts import collect_user, set_watch
from ingestion.models import ChangeThread, Classification, Item, Source, ThreadDocument
from ingestion.publications import enrich

if os.environ.get("E2E_ALLOW_SEED") != "1":
    sys.exit("Seed refused: set E2E_ALLOW_SEED=1 on a throwaway database.")
if connection.settings_dict["NAME"] != "geoklimat_e2e_tests":
    sys.exit("Seed refused: use the geoklimat_e2e_tests database from e2e/compose.yaml.")
username, password = os.environ.get("E2E_USER"), os.environ.get("E2E_PASSWORD")
if not username or not password:
    sys.exit("Seed refused: set E2E_USER and E2E_PASSWORD.")

with transaction.atomic():
    if get_user_model().objects.exists():
        sys.exit("Seed refused: this database already holds accounts.")
    if Item.objects.exists() or Source.objects.filter(slug="e2e-source").exists():
        sys.exit("Seed refused: this database already holds collected items or E2E fixtures.")
    user = get_user_model().objects.create_user(username=username, password=password, is_staff=True)
    source = Source.objects.create(
        slug="e2e-source",
        name="Źródło testowe",
        organization="E2E",
        adapter="web",
        url="https://www.gov.pl/e2e",
        language="pl",
        enabled=True,
        last_success_at=timezone.now(),
    )
    for external_id, title, kind in (
        ("e2e-news", "E2E komunikat o jakości powietrza", "Komunikat"),
        ("e2e-consultation", "E2E konsultacje projektu rozporządzenia", "Konsultacje"),
    ):
        item = Item.objects.create(
            source=source,
            external_id=external_id,
            title=title,
            url=f"https://www.gov.pl/e2e/{external_id}",
            published_at=timezone.now(),
            content_hash=external_id,
            metadata={"record_kind": "news"},
        )
        Classification.objects.create(
            item=item, kind=kind, auto_state="accepted", rule_version="e2e", score=90
        )
        if external_id == "e2e-consultation":
            for description in (
                "Uwagi można przesłać listownie.",
                "Uwagi można przesłać przez formularz.",
            ):
                item.summary = description
                item.content_hash = Entry(
                    key=external_id,
                    title=title,
                    url=item.url,
                    summary=description,
                    published=item.published_at.isoformat(),
                    metadata=item.metadata,
                ).digest()
                item.save(update_fields=["summary", "content_hash"])
                enrich(item)
            thread = ChangeThread.objects.create(title="E2E zmiana w obserwowanych konsultacjach")
            set_watch(user, thread, True)
            ThreadDocument.objects.create(
                thread=thread,
                item=item,
                included=True,
                reason="Dokument konsultacji",
                item_hash=item.content_hash,
                author=user,
            )
            collect_user(user.pk, timezone.now())
print("E2E seed ready.")
