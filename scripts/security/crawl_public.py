"""Leak check of the public read-only server. Read-only: GET/HEAD/POST probes only.

Run against the local instance only, e.g. from the local web container:
    docker compose exec web python scripts/security/crawl_public.py http://web-public:8000
It follows same-site links (up to --limit pages), probes paths that must not exist and
looks in every response for traces of the PC, secrets, accounts and debug output.
Exit code 1 when anything suspicious is found. See SECURITY.md.
"""

import argparse
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from html.parser import HTMLParser
from pathlib import Path

DENY = Path(__file__).resolve().parent.parent / "showcase" / "deny-patterns.txt"
EXTRA = [
    r"Traceback \(most recent call last\)",
    r"Exception Value",
    r"DEBUG\s*=\s*True",
    r"settings\.py",
    r"/usr/local/lib/python",
    r"/app/[a-z_]+/[a-z_]+\.py",
    r"\\\\wsl",
    r"SECRET_KEY|POSTGRES_PASSWORD|DJANGO_SECRET",
    r"csrfmiddlewaretoken",
    r"pbkdf2_sha256\$",
    r"BEGIN [A-Z ]*PRIVATE KEY",
    r"\b(?:10|127|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?:\d{2,5}\b",
    r"ollama|(?:localhost|host\.docker\.internal|127\.0\.0\.1):\d{2,5}",
    r"geoklimat_public|ingestion_[a-z]+ ",
]
# Weak signals: collected publications and provider data legitimately contain office
# e-mail addresses, the owner's first name (e.g. street names) and drive-like strings. They are
# listed once as NOTE for a human look and do not fail the scan.
NOTES = [
    r"[A-Za-z0-9._%+-]+@(?!example\.)[A-Za-z0-9.-]+\.(?:pl|com|eu|net|org)\b",
    r".{0,40}Pawe[lł].{0,20}",
    r"gmail\.com",
    r"\b[A-Za-z]:\\\\?[A-Za-z]",
]
NOTE_RULES = {r"Pawe[lł]", r"gmail\.com", r"\b[A-Za-z]:\\"}
MUST_NOT_EXIST = [
    "/.env",
    "/.env.public",
    "/.git/config",
    "/backups/",
    "/compose.yaml",
    "/manage.py",
    "/static/../manage.py",
    "/static/",
    "/media/",
    "/admin/",
    "/admin/login/",
    "/accounts/login/",
    "/accounts/logout/",
    "/alerts/",
    "/quality/",
    "/quality/gaps/",
    "/pilot/",
    "/ai/",
    "/data/storage/",
    "/data/files/1/download/",
    "/data/harvests/1/download/",
    "/registry/readiness/",
    "/__debug__/",
    "/server-status",
]


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in {"href", "src", "action"} and value:
                self.links.append(value)


def fetch(url, host, method="GET"):
    request = urllib.request.Request(url, method=method, headers={"Host": host})
    opener = urllib.request.build_opener(NoRedirect)
    for attempt in range(3):
        try:
            with opener.open(request, timeout=40) as response:
                return response.status, dict(response.headers), response.read(3_000_000)
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read(200_000)
        except OSError:
            # A gunicorn worker recycling (--max-requests) can reset one connection.
            if attempt == 2:
                raise
            time.sleep(2)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def patterns():
    lines = [line.strip() for line in DENY.read_text(encoding="utf-8").splitlines()]
    rules = [line for line in lines if line and not line.startswith("#")] + EXTRA
    rules = [rule for rule in rules if rule not in NOTE_RULES]
    return [(rule, re.compile(rule, re.IGNORECASE)) for rule in rules]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base", help="e.g. http://web-public:8000")
    parser.add_argument("--host", default="127.0.0.1", help="Host header (in ALLOWED_HOSTS)")
    parser.add_argument("--limit", type=int, default=400)
    args = parser.parse_args()
    base = args.base.rstrip("/")
    rules = patterns()
    findings = []
    notes = {}
    note_rules = [re.compile(rule, re.IGNORECASE) for rule in NOTES]
    statuses = {}

    def check(path, status, headers, body):
        text = body.decode("utf-8", "replace")
        header_text = "\n".join(f"{key}: {value}" for key, value in headers.items())
        for rule, regex in rules:
            for where, content in (("body", text), ("headers", header_text)):
                match = regex.search(content)
                if match:
                    findings.append(f"{path} [{where}] /{rule}/ -> {match.group(0)[:80]!r}")
        for regex in note_rules:
            for match in regex.finditer(text):
                notes.setdefault(" ".join(match.group(0).split()), path)
        if "Set-Cookie" in headers or "set-cookie" in headers:
            findings.append(f"{path} sets a cookie")
        if status >= 500:
            findings.append(f"{path} answered {status}")

    for path in MUST_NOT_EXIST:
        status, headers, body = fetch(base + path, args.host)
        statuses[path] = status
        check(path, status, headers, body)
        if status not in {404, 400} and not (path == "/static/" and status == 404):
            findings.append(f"{path} answered {status}, expected 404")
    status, headers, body = fetch(base + "/accounts/login/", args.host, "POST")
    if status != 405:
        findings.append(f"POST /accounts/login/ answered {status}, expected 405")
    status, _, _ = fetch(base + "/", "evil.example")
    if status != 400:
        findings.append(f"foreign Host header answered {status}, expected 400")
    status, headers, _ = fetch(base + "/", args.host)
    for header in ["Content-Security-Policy", "Strict-Transport-Security", "X-Frame-Options"]:
        if header not in headers:
            findings.append(f"/ lacks {header}")
    server = headers.get("Server", "")
    if re.search(r"\d", server):
        findings.append(f"Server header shows a version: {server}")

    queue, seen = deque(["/"]), {"/"}
    while queue and len(statuses) < args.limit + len(MUST_NOT_EXIST):
        path = queue.popleft()
        status, headers, body = fetch(base + path, args.host)
        statuses[path] = status
        check(path, status, headers, body)
        if "html" not in headers.get("Content-Type", ""):
            continue
        links = Links()
        links.feed(body.decode("utf-8", "replace"))
        for link in links.links:
            parsed = urllib.parse.urlparse(link)
            if parsed.scheme or parsed.netloc or not parsed.path.startswith("/"):
                continue
            target = parsed.path + (f"?{parsed.query}" if parsed.query else "")
            if target not in seen:
                seen.add(target)
                queue.append(target)

    counts = {}
    for status in statuses.values():
        counts[status] = counts.get(status, 0) + 1
    print(f"Checked {len(statuses)} paths; statuses {dict(sorted(counts.items()))}")
    for finding in sorted(set(findings)):
        print("FINDING", finding)
    for value, path in sorted(notes.items())[:200]:
        print("NOTE", repr(value), "first seen at", path)
    print(f"Notes (public data, look once): {len(notes)}")
    print("RESULT", "FAIL" if findings else "PASS")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
