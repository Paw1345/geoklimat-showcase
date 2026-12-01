"""Database role of the public read-only server (config.settings.public).

The role may only SELECT, every transaction is read-only, statements stop after
five seconds and tables holding accounts, sessions, watches, alerts or AI drafts
are not readable (of AI drafts only the id, impact and state columns). There are
no default privileges: a table added by a later migration stays unreadable (fail
closed) until ``public_db_role --apply`` runs again.
"""

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.sessions.models import Session
from django.db import connection

from core.models import LoginWindow
from ingestion.ai_models import AIDraft
from ingestion.alert_models import AlertPreference, Notification
from ingestion.change_models import ThreadWatch

ROLE = "geoklimat_public"
STATEMENT_TIMEOUT = "5s"
AI_DRAFT_PUBLIC_COLUMNS = ("id", "impact_id", "state")


def private_tables():
    user = get_user_model()
    models = [user, Group, Permission, Session, LogEntry, LoginWindow]
    models += [AIDraft, AlertPreference, Notification, ThreadWatch]
    tables = {model._meta.db_table for model in models}
    tables |= {user.groups.through._meta.db_table, user.user_permissions.through._meta.db_table}
    tables.add(Group.permissions.through._meta.db_table)
    return sorted(tables)


def statements(role=ROLE):
    q = connection.ops.quote_name
    name = q(role)
    database = q(connection.settings_dict["NAME"])
    sql = [
        f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {name}",
        f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {name}",
        f"GRANT CONNECT ON DATABASE {database} TO {name}",
        f"GRANT USAGE ON SCHEMA public TO {name}",
        f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {name}",
    ]
    sql += [f"REVOKE ALL ON TABLE {q(table)} FROM {name}" for table in private_tables()]
    # Public change threads show whether an approved assessment came from an AI draft.
    columns = ", ".join(q(column) for column in AI_DRAFT_PUBLIC_COLUMNS)
    sql.append(f"GRANT SELECT ({columns}) ON TABLE {q(AIDraft._meta.db_table)} TO {name}")
    sql += [
        f"ALTER ROLE {name} SET default_transaction_read_only = on",
        f"ALTER ROLE {name} SET statement_timeout = '{STATEMENT_TIMEOUT}'",
        f"ALTER ROLE {name} SET idle_in_transaction_session_timeout = '10s'",
    ]
    return sql


def apply(password=None, role=ROLE):
    """Create or update the role. A password is required only to create it."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
        exists = cursor.fetchone() is not None
        name = connection.ops.quote_name(role)
        if not exists and not password:
            raise ValueError("POSTGRES_PUBLIC_PASSWORD is required to create the role.")
        if password:
            verb = "ALTER" if exists else "CREATE"
            cursor.execute(
                f"{verb} ROLE {name} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                "NOINHERIT CONNECTION LIMIT 20 PASSWORD %s",
                [password],
            )
        for statement in statements(role):
            cursor.execute(statement)
    return not exists
