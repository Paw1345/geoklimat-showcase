"""Read-only server published to the internet through the tunnel (compose.public.yaml).

It inherits every production guard (random secret key, explicit hosts, real database
password) and narrows the site to the public read-only routes. The tunnel terminates
HTTPS and forwards plain HTTP to 127.0.0.1, without trusted forwarding headers, so
Django does not redirect to HTTPS itself and keeps no cookies of its own.
"""

from .production import *  # noqa: F403

PUBLIC_READ_ONLY = True
SECURE_SSL_REDIRECT = False
# Forwarding headers cannot be trusted here; HTTPS is guaranteed by the tunnel itself.
SECURE_PROXY_SSL_HEADER = None
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
CSRF_TRUSTED_ORIGINS = []
# HTTPS and HSTS come from the tunnel and PublicReadOnlyMiddleware (W004, W008 do not apply).
SILENCED_SYSTEM_CHECKS = ["security.W004", "security.W008"]
# Defence in depth next to the read-only role (core/public_db.py): every transaction is
# read-only and a statement stops after five seconds, so heavy requests cannot hold the
# database shared with the local server and the worker.
DATABASES["default"]["OPTIONS"]["options"] += (  # noqa: F405
    " -c default_transaction_read_only=on -c statement_timeout=5000"
)
