"""
Route sweep: NO endpoint may answer 5xx (or raise) because of what a client sends.

Every URL pattern of the project is called with every HTTP method, as an anonymous visitor and as a
signed-in customer, with empty, wrong-typed and oversized bodies. Expected failures are 4xx; a 5xx
or an exception means unvalidated input reached the database / service layer.
"""
import re

import pytest
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

SAMPLES = {"int": "1", "slug": "x", "str": "x", "uuid": "00000000-0000-0000-0000-000000000000", "path": "x/y"}
METHODS = ("get", "post", "put", "patch", "delete", "options")
SKIP_PREFIXES = ("admin/", "__debug__/", "static/", "media/")   # Django admin site + dev tooling
PAYLOADS = [
    {},
    {"id": "abc", "quantity": "x", "email": 123, "token": ["a"], "product_id": {"a": 1}, "variant_id": None},
    {"name": "A" * 100_000, "message": "B" * 100_000, "email": "e@" + "c" * 5000 + ".com", "token": "T" * 100_000},
    {"rating": 99, "quantity": -5, "variant_id": 2**63, "product_id": -1, "shipping_address": "not-a-dict"},
]


def _walk(patterns, prefix=""):
    for entry in patterns:
        if isinstance(entry, URLResolver):
            yield from _walk(entry.url_patterns, prefix + str(entry.pattern))
        elif isinstance(entry, URLPattern):
            yield prefix + str(entry.pattern)


def _concrete(route):
    route = re.sub(r"<(?:(\w+):)?\w+>", lambda m: SAMPLES.get(m.group(1) or "str", "x"), route)
    return "/" + route.lstrip("^").rstrip("$")


ROUTES = sorted({_concrete(r) for r in _walk(get_resolver().url_patterns) if not r.startswith(SKIP_PREFIXES)})


def test_the_sweep_actually_covers_the_api():
    assert len(ROUTES) > 60
    for expected in ("/api/checkout/", "/api/cart/", "/api/accounts/login/", "/api/newsletter/unsubscribe/",
                     "/api/webhooks/stripe/", "/api/admin/login/", "/health/"):
        assert expected in ROUTES


@pytest.mark.parametrize("who", ["anonymous", "customer"])
def test_no_route_ever_returns_5xx(who, user):
    client = APIClient(raise_request_exception=True)
    if who == "customer":
        client.force_authenticate(user=user)
    failures = []
    for path in ROUTES:
        for method in METHODS:
            payloads = [None] if method in ("get", "delete", "options") else PAYLOADS
            for payload in payloads:
                kwargs = {} if payload is None else {"data": payload, "format": "json"}
                try:
                    response = getattr(client, method)(path, **kwargs)
                    code = response.status_code
                except Exception as exc:  # an unhandled exception is a 500 in production
                    code = f"EXC {type(exc).__name__}: {str(exc)[:80]}"
                if not isinstance(code, int) or code >= 500:
                    failures.append(f"{method.upper():7} {path}  ->  {code}")
    assert not failures, "5xx / exceptions:\n" + "\n".join(sorted(set(failures))[:40])


def test_api_docs_page_still_renders_and_rejects_other_methods_cleanly():
    client = APIClient()
    assert client.get("/api/docs/").status_code == 200
    assert client.get("/api/redoc/").status_code == 200
    assert client.options("/api/docs/").status_code == 405     # was an unhandled TemplateDoesNotExist (500)
