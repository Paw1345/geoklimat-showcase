import io
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from ingestion import test_marine_partial_profile
from ingestion.marine_history import MarineProfileState
from ingestion.marine_models import MarineCatalogueReport
from ingestion.service import ingest_source


class MarinePartialActivationTests(TestCase):
    """Worker runs the partial profile after audit and activation (decision 2026-12-07)."""

    base = test_marine_partial_profile.MarinePartialProfileTests
    setUp, replies, audit = base.setUp, base.replies, base.audit

    def activate(self, apply=False):
        out = io.StringIO()
        call_command("activate_marine_partial", apply=apply, stdout=out)
        return out.getvalue()

    def test_audit_activate_and_worker_skip_incomplete_products(self):
        MarineProfileState.objects.create(source=self.source, profile="partial")
        self.http.get.side_effect = self.replies()
        self.audit()
        self.assertIn("P2", self.activate())
        self.source.refresh_from_db()
        self.assertFalse(self.source.enabled)
        self.assertIn("Applied", self.activate(apply=True))
        self.source.refresh_from_db()
        self.assertTrue(self.source.enabled and self.source.activation_approved)
        self.http.get.side_effect = self.replies()
        run = ingest_source(self.source, self.http)
        self.assertEqual((run.status, run.created, run.rejected), ("partial", 1, 1))
        self.assertEqual(MarineCatalogueReport.objects.get(run=run).payload["valid_count"], 1)
        self.assertEqual(list(self.source.items.values_list("title", flat=True)), ["Sea"])
        with self.assertRaises(CommandError):
            self.activate(apply=True)

    def test_activation_needs_current_generation_partial_audit(self):
        with self.assertRaises(CommandError):
            self.activate(apply=True)
        MarineProfileState.objects.create(source=self.source, profile="partial")
        with self.assertRaises(CommandError):
            self.activate(apply=True)
        self.http.get.side_effect = self.replies()
        self.audit()
        state = MarineProfileState.objects.get(source=self.source)
        state.generation += 1
        state.save()
        with self.assertRaises(CommandError):
            self.activate(apply=True)
        self.source.refresh_from_db()
        self.assertFalse(self.source.enabled or self.source.activation_approved)

    def test_busy_lock_refuses(self):
        with patch("ingestion.management.commands.activate_marine_partial.batch_lock") as lock:
            lock.return_value.__enter__.return_value = False
            with self.assertRaises(CommandError):
                self.activate(apply=True)
