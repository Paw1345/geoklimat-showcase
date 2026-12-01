from datetime import timedelta
from ipaddress import ip_address

from django.conf import settings
from django.db import DatabaseError, transaction
from django.http import HttpResponse, HttpResponseNotAllowed, HttpResponseNotFound
from django.urls import Resolver404, resolve
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.deprecation import MiddlewareMixin

from core.models import LoginWindow

WINDOW_SECONDS = 300
MAX_ATTEMPTS = 30
PERMISSIONS_POLICY = (
    "camera=(), microphone=(), geolocation=(), payment=(), usb=(), "
    "serial=(), bluetooth=(), display-capture=()"
)


@transaction.atomic
def reserve_attempt(address, now=None):
    now = now or timezone.now()
    try:
        address = str(ip_address(address))
    except ValueError:
        address = "unknown"
    bucket = int(now.timestamp()) // WINDOW_SECONDS
    key = salted_hmac("geoklimat-login", f"{address}:{bucket}", algorithm="sha256").hexdigest()
    expiry = now + timedelta(seconds=WINDOW_SECONDS - int(now.timestamp()) % WINDOW_SECONDS)
    row, _ = LoginWindow.objects.get_or_create(key=key, defaults={"expires_at": expiry})
    row = LoginWindow.objects.select_for_update().get(pk=row.pk)
    if row.attempts >= MAX_ATTEMPTS:
        return max(1, int((row.expires_at - now).total_seconds()))
    row.attempts += 1
    row.save(update_fields=["attempts"])
    return 0


class BrowserProtectionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; font-src 'self'; object-src 'none'; "
            "base-uri 'self'; form-action 'self'; frame-ancestors 'none'",
        )
        response.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        response.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        # Pages rendered for a signed-in user must never be stored by a shared cache.
        session = getattr(request, "session", None)
        if session is not None and session.accessed and not response.has_header("Cache-Control"):
            response["Cache-Control"] = "private"
        return response


class LoginRateMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.method != "POST" or request.path_info not in {
            "/accounts/login/",
            "/admin/login/",
        }:
            return None
        # Never trust user-supplied forwarding headers. Proxy deployment needs edge limits.
        try:
            wait = reserve_attempt(request.META.get("REMOTE_ADDR", ""))
        except DatabaseError:
            response = HttpResponse("Logowanie chwilowo niedostępne.", status=503)
        else:
            if not wait:
                return None
            response = HttpResponse(
                "Zbyt wiele prób logowania. Spróbuj ponownie później.", status=429
            )
            response["Retry-After"] = str(wait)
        response["Cache-Control"] = "no-store"
        return response


# Routes the public, read-only server may answer. Everything else (login, admin, editor,
# staff and any POST) answers 404/405 there; core/test_security.py keeps this in step
# with the ACCESS table so a new route is never public by accident.
PUBLIC_ROUTES = frozenset(
    {
        "home",
        "information",
        "search",
        "legal_catalog",
        "legal_detail",
        "legal_deadlines",
        "change_catalog",
        "change_detail",
        "data_catalog",
        "data_coverage",
        "data_detail",
        "data_download",
        "prtr_search",
        "crfop_search",
        "mwp_search",
        "funding_local_search",
        "registry",
        "registry_sheet",
        "registry_detail",
        "item_history",
        "live",
        "ready",
    }
)


class PublicReadOnlyMiddleware:
    """Active only when settings.PUBLIC_READ_ONLY: the server published to the internet."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.enabled = getattr(settings, "PUBLIC_READ_ONLY", False)

    def __call__(self, request):
        if not self.enabled:
            return self.get_response(request)
        if request.method not in {"GET", "HEAD"}:
            return HttpResponseNotAllowed(["GET", "HEAD"])
        # Every visitor is anonymous: no session or account lookup reaches the database.
        request.COOKIES = {}
        try:
            name = resolve(request.path_info).url_name
        except Resolver404:
            name = None
        if name not in PUBLIC_ROUTES:
            response = HttpResponseNotFound(
                "Nie znaleziono.", content_type="text/plain; charset=utf-8"
            )
        else:
            response = self.get_response(request)
        # The tunnel serves only HTTPS, but Django cannot see that (no trusted header).
        response.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response


def public_mode(request):
    return {"public_read_only": getattr(settings, "PUBLIC_READ_ONLY", False)}
