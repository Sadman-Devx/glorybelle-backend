"""
POST /api/webhooks/stripe/ — the HTTP layer, with really signed payloads.

Stripe sends no JWT / no CSRF token: the ONLY thing that authenticates a call is the signature.
"""
import hashlib
import hmac
import json
import time
from unittest.mock import patch

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.cart import services as cart_services
from apps.cart.models import Cart
from apps.catalog.models import Category, Product, ProductVariant
from apps.orders import services as order_services
from apps.payments.models import Payment, ProcessedWebhookEvent

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("mail_tasks_mocked")]
URL = "/api/webhooks/stripe/"
SECRET = "whsec_unit_test_secret"
SHIP = {"first_name": "A", "last_name": "B", "line1": "Via 1", "city": "Roma",
        "province": "RM", "postal_code": "00100", "country": "IT"}


@pytest.fixture(autouse=True)
def webhook_secret():
    with override_settings(STRIPE_WEBHOOK_SECRET=SECRET):
        yield


@pytest.fixture
def mail_tasks_mocked():
    with patch("apps.invoicing.tasks.send_order_confirmation_email.delay"), \
         patch("apps.invoicing.tasks.generate_invoice.delay"):
        yield


@pytest.fixture
def paid_candidate(user):
    cat = Category.objects.create(name="C", slug="c-wh")
    prod = Product.objects.create(category=cat, name="P", slug="p-wh", base_price="40.00", metal="gold")
    var = ProductVariant.objects.create(product=prod, metal="gold", size="1", sku="WH-1", stock_quantity=10)
    cart = Cart.objects.create(user=user)
    cart_services.add_to_cart(cart, var.id, quantity=2)
    order = order_services.create_order_from_cart(cart=cart, email=user.email, shipping_address_data=SHIP, user=user)
    Payment.objects.create(order=order, stripe_payment_intent_id="pi_view", amount=order.total, currency="EUR",
                           status="pending", idempotency_key="k-view")
    return order, var


def post(body, secret=SECRET, ts=None, signature=None, raw=None, client=None):
    payload = raw if raw is not None else json.dumps(body)
    ts = int(time.time()) if ts is None else ts
    sig = signature if signature is not None else "t=%d,v1=%s" % (
        ts, hmac.new(secret.encode(), f"{ts}.{payload}".encode(), hashlib.sha256).hexdigest())
    return (client or APIClient()).post(URL, data=payload, content_type="application/json", HTTP_STRIPE_SIGNATURE=sig)


def event(kind="payment_intent.succeeded", pi="pi_view", evt="evt_1"):
    return {"id": evt, "object": "event", "type": kind, "data": {"object": {"id": pi, "object": "payment_intent"}}}


# ----------------------------------------------------------------- authentication = signature
def test_unsigned_request_is_rejected(paid_candidate):
    r = APIClient().post(URL, data=json.dumps(event()), content_type="application/json")
    assert r.status_code == 400
    assert paid_candidate[0].__class__.objects.get(pk=paid_candidate[0].pk).status == "pending"


@pytest.mark.parametrize("kwargs", [
    {"secret": "whsec_attacker"},                                 # signed with the wrong secret
    {"ts": int(time.time()) - 3600},                              # valid signature, replayed an hour later
    {"signature": "t=1,v1=deadbeef"},                             # garbage signature
    {"signature": "nonsense"},
])
def test_forged_or_replayed_signatures_are_rejected(paid_candidate, kwargs):
    assert post(event(), **kwargs).status_code == 400
    assert not ProcessedWebhookEvent.objects.exists()


def test_signed_but_not_json_is_a_400_not_a_500(paid_candidate):
    assert post(None, raw="this is not json").status_code == 400


def test_only_post_is_allowed():
    assert APIClient().get(URL).status_code == 405


def test_csrf_protection_does_not_apply_to_stripe(paid_candidate):
    strict = APIClient(enforce_csrf_checks=True)
    assert post(event(), client=strict).status_code == 200


# ------------------------------------------------------------------------------- dispatch
def test_payment_succeeded_marks_the_order_paid_and_takes_stock(paid_candidate):
    order, variant = paid_candidate
    assert post(event()).json() == {"received": True}
    order.refresh_from_db(); variant.refresh_from_db()
    assert order.status == "paid" and variant.stock_quantity == 8


def test_the_same_event_delivered_twice_is_processed_once(paid_candidate):
    order, variant = paid_candidate
    assert post(event()).status_code == 200
    assert post(event()).status_code == 200
    variant.refresh_from_db()
    assert variant.stock_quantity == 8 and ProcessedWebhookEvent.objects.count() == 1


def test_payment_failed_cancels_the_order(paid_candidate):
    order, _ = paid_candidate
    assert post(event("payment_intent.payment_failed", evt="evt_f")).status_code == 200
    order.refresh_from_db()
    assert order.status == "cancelled"


def test_unknown_payment_intent_asks_stripe_to_retry_and_is_not_recorded():
    r = post(event(pi="pi_not_ours", evt="evt_unknown"))
    assert r.status_code == 500                                    # deliberate: Stripe retries it later
    assert not ProcessedWebhookEvent.objects.filter(stripe_event_id="evt_unknown").exists()


def test_event_types_we_do_not_handle_are_acknowledged(paid_candidate):
    assert post(event("charge.refunded", evt="evt_x")).json() == {"received": True}
    assert not ProcessedWebhookEvent.objects.exists()
