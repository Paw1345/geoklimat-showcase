"""Strip account data from a scratch copy of the database before it goes to the cloud server.

The copy keeps every collected record, registry entry, change thread and assessment.
Users stay as rows because assessments and AI drafts point at them (PROTECT), but each
becomes an inactive pseudonymous author ``autor-<id>`` with no password, e-mail, name,
group or permission. Sessions, the admin log, login windows, alerts, notifications and
thread watches are deleted; AI drafts keep only their id, links and state.

It runs only on a database whose name starts with ``cloud_copy_``, never on the working
database (scripts/cloud/make-copy-db.sh creates such a copy).
"""

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.sessions.models import Session
from django.db import connection, transaction

from core.models import LoginWindow
from ingestion.ai_models import AIDraft
from ingestion.alert_models import AlertPreference, Notification
from ingestion.change_models import ThreadWatch

COPY_PREFIX = "cloud_copy_"
DELETED_MODELS = (Session, LogEntry, LoginWindow, Notification, AlertPreference, ThreadWatch)


class NotACopyError(RuntimeError):
    pass


def database_name():
    return connection.settings_dict["NAME"]


def check_is_copy(name=None):
    name = database_name() if name is None else name
    if not name.startswith(COPY_PREFIX):
        raise NotACopyError(
            f"Database {name!r} is not a cloud copy; its name must start with {COPY_PREFIX!r}."
        )


@transaction.atomic
def sanitize():
    """Return counts of changed rows by kind. Refuses to run outside a cloud copy."""
    check_is_copy()
    counts = {}
    # Notification.digest points at Notification itself; one delete handles it.
    for model in DELETED_MODELS:
        counts[model._meta.label] = model.objects.all().delete()[0]
    counts["ai_drafts_cleared"] = AIDraft.objects.update(
        input_data={}, output={}, error="", model_name="", prompt_version=""
    )
    user_model = get_user_model()
    users = 0
    for user in user_model.objects.all():
        user.username = f"autor-{user.pk}"
        user.set_unusable_password()
        user.email = ""
        user.first_name = ""
        user.last_name = ""
        user.is_active = False
        user.is_staff = False
        user.is_superuser = False
        user.save()
        user.groups.clear()
        user.user_permissions.clear()
        users += 1
    counts["users_pseudonymised"] = users
    Group.permissions.through.objects.all().delete()
    counts["groups"] = Group.objects.all().delete()[0]
    return counts


def leftovers():
    """Rows that must be zero in a sanitized copy; checked before the copy is dumped."""
    user_model = get_user_model()
    found = {model._meta.label: model.objects.count() for model in DELETED_MODELS}
    found["users_with_login"] = user_model.objects.exclude(
        is_active=False, is_staff=False, is_superuser=False, email=""
    ).count() + sum(1 for user in user_model.objects.all() if user.has_usable_password())
    found["users_not_pseudonymised"] = sum(
        1 for user in user_model.objects.all() if user.username != f"autor-{user.pk}"
    )
    found["ai_drafts_with_content"] = (
        AIDraft.objects.exclude(input_data={}).count() + AIDraft.objects.exclude(output={}).count()
    )
    found["groups"] = Group.objects.count()
    return {key: value for key, value in found.items() if value}
