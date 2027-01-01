from io import StringIO
from unittest.mock import patch

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from core import cloud_copy
from core.models import LoginWindow
from ingestion.alert_models import AlertPreference
from ingestion.models import AIDraft, ChangeThread, Item, Source


def as_copy(name="cloud_copy_20261208"):
    return patch.object(cloud_copy, "database_name", return_value=name)


class CloudCopyTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_superuser(
            "owner", "owner@example.invalid", "long-enough-password-123", first_name="P"
        )
        group = Group.objects.create(name="redakcja")
        group.permissions.add(Permission.objects.first())
        self.admin.groups.add(group)
        AlertPreference.objects.create(user=self.admin)
        LoginWindow.objects.create(key="k" * 64, expires_at=timezone.now())
        Session.objects.create(session_key="s" * 32, session_data="x", expire_date=timezone.now())
        LogEntry.objects.create(user=self.admin, action_flag=1, object_repr="x")
        source = Source.objects.create(
            slug="cc", name="Źródło", adapter="feed", url="https://example.org/f", enabled=True
        )
        item = Item.objects.create(
            source=source,
            external_id="1",
            title="T",
            url="https://example.org/1",
            content_hash="1" * 64,
        )
        thread = ChangeThread.objects.create(title="Wątek")
        self.draft = AIDraft.objects.create(
            thread=thread,
            item=item,
            created_by=self.admin,
            state="accepted",
            input_data={"tekst": "prywatny"},
            input_hash="a" * 64,
            item_hash="b" * 64,
            output={"szkic": "prywatny"},
        )

    def test_refuses_the_working_database(self):
        with as_copy("geoklimat"), self.assertRaises(CommandError):
            call_command("sanitize_cloud_copy", "--apply", stdout=StringIO())
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.username, "owner")
        self.assertTrue(self.admin.has_usable_password())

    def test_check_fails_before_and_passes_after_apply(self):
        with as_copy():
            with self.assertRaisesMessage(CommandError, "users_with_login"):
                call_command("sanitize_cloud_copy", stdout=StringIO())
            out = StringIO()
            call_command("sanitize_cloud_copy", "--apply", stdout=out)
            self.assertIn("holds no account data", out.getvalue())
            self.assertEqual(cloud_copy.leftovers(), {})
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.username, f"autor-{self.admin.pk}")
        self.assertFalse(self.admin.has_usable_password())
        self.assertFalse(self.admin.is_active or self.admin.is_staff or self.admin.is_superuser)
        self.assertEqual((self.admin.email, self.admin.first_name), ("", ""))
        for model in cloud_copy.DELETED_MODELS + (Group,):
            self.assertFalse(model.objects.exists(), model)
        self.assertTrue(Permission.objects.exists())
        self.draft.refresh_from_db()
        self.assertEqual(
            (self.draft.input_data, self.draft.output, self.draft.state), ({}, {}, "accepted")
        )
