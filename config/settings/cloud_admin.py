"""Full application on the cloud server, reachable only through an SSH tunnel (compose.cloud.yaml).

It keeps every production guard (random key, explicit hosts, real database password,
DEBUG off) but listens on the server's 127.0.0.1 only. The owner opens it as
http://localhost:8001 through ``ssh -L``; SSH encrypts the connection and browsers treat
localhost as a secure origin, so Django must not redirect to HTTPS or send HSTS here.
"""

from .production import *  # noqa: F403

SECURE_SSL_REDIRECT = False
SECURE_PROXY_SSL_HEADER = None
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
# Secure cookies work on http://localhost in current browsers; keep them.
# HTTPS comes from the SSH tunnel (W004, W008 do not apply).
SILENCED_SYSTEM_CHECKS = ["security.W004", "security.W008"]
