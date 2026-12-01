import os
import runpy
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase

from ingestion.models import Classification, Item, Source


class E2ESeedSafetyTests(TestCase):
    def run_seed(self, database_name="geoklimat_e2e_tests", **overrides):
        environment = {
            "E2E_ALLOW_SEED": "1",
            "E2E_USER": "e2e-tester",
            "E2E_PASSWORD": "test-password-only",
        }
        environment.update(overrides)
        with (
            patch.dict(os.environ, environment),
            patch.dict(connection.settings_dict, {"NAME": database_name}),
        ):
            return runpy.run_path(str(Path(settings.BASE_DIR) / "e2e" / "seed.py"))

    def test_refuses_normal_database(self):
        with self.assertRaises(SystemExit):
            self.run_seed(database_name="geoklimat")
        self.assertFalse(get_user_model().objects.exists())

    def test_requires_explicit_disposable_database_and_credentials(self):
        for overrides in (
            {"E2E_ALLOW_SEED": ""},
            {"E2E_USER": ""},
            {"E2E_PASSWORD": ""},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(SystemExit):
                self.run_seed(**overrides)
        self.assertFalse(get_user_model().objects.exists())
        self.assertFalse(Source.objects.exists())

    def test_never_changes_existing_account(self):
        user = get_user_model().objects.create_user(username="e2e-tester", password="original")
        with self.assertRaises(SystemExit):
            self.run_seed()
        user.refresh_from_db()
        self.assertFalse(user.is_staff)
        self.assertTrue(user.check_password("original"))
        self.assertFalse(Item.objects.exists())

    def test_refuses_database_with_another_account(self):
        get_user_model().objects.create_user(username="owner")
        with self.assertRaises(SystemExit):
            self.run_seed()
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertFalse(Source.objects.exists())

    def test_refuses_collected_items(self):
        source = Source.objects.create(slug="existing", name="Existing", url="https://example.org")
        Item.objects.create(source=source, external_id="existing", title="Existing")
        with self.assertRaises(SystemExit):
            self.run_seed()
        self.assertFalse(get_user_model().objects.exists())
        self.assertEqual(Item.objects.count(), 1)

    def test_refuses_existing_e2e_source(self):
        Source.objects.create(slug="e2e-source", name="Existing", url="https://example.org")
        with self.assertRaises(SystemExit):
            self.run_seed()
        self.assertFalse(get_user_model().objects.exists())

    def test_failure_rolls_back_entire_seed(self):
        with patch.object(
            Classification.objects, "create", side_effect=RuntimeError("fixture failure")
        ):
            with self.assertRaisesMessage(RuntimeError, "fixture failure"):
                self.run_seed()
        self.assertFalse(get_user_model().objects.exists())
        self.assertFalse(Source.objects.exists())
        self.assertFalse(Item.objects.exists())

    def test_seeds_disposable_database_and_refuses_second_run(self):
        self.run_seed()
        user = get_user_model().objects.get(username="e2e-tester")
        self.assertTrue(user.is_staff)
        self.assertTrue(user.check_password("test-password-only"))
        self.assertEqual(Item.objects.count(), 2)
        with self.assertRaises(SystemExit):
            self.run_seed()
