"""A slow or dead Stripe must fail fast with a clean 503, not hang a gunicorn worker for 80 s."""
import socket
import threading
import time

import pytest
import stripe
from django.test import override_settings

from apps.cart import services as cart_services
from apps.cart.models import Cart
from apps.catalog.models import Category, Product, ProductVariant
from apps.orders import services as order_services
from apps.payments import stripe_client
from core.exceptions import PaymentServiceUnavailable

pytestmark = pytest.mark.django_db
SHIP = {"first_name": "A", "last_name": "B", "line1": "Via 1", "city": "Roma",
        "province": "RM", "postal_code": "00100", "country": "IT"}


@pytest.fixture
def black_hole():
    """A TCP server that accepts connections and never answers (what a hung Stripe looks like)."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(8)
    held = []
    stop = threading.Event()

    def accept():
        server.settimeout(0.2)
        while not stop.is_set():
            try:
                held.append(server.accept()[0])
            except OSError:
                pass

    t = threading.Thread(target=accept, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{server.getsockname()[1]}"
    stop.set(); t.join(1); server.close()
    for c in held:
        c.close()


@pytest.fixture
def order(user):
    cat = Category.objects.create(name="C", slug="c-net")
    prod = Product.objects.create(category=cat, name="P", slug="p-net", base_price="10.00", metal="gold")
    var = ProductVariant.objects.create(product=prod, metal="gold", size="1", sku="NET-1", stock_quantity=5)
    cart = Cart.objects.create(user=user)
    cart_services.add_to_cart(cart, var.id, quantity=1)
    return order_services.create_order_from_cart(cart=cart, email=user.email, shipping_address_data=SHIP, user=user)


def test_defaults_are_shorter_than_the_gunicorn_worker_timeout():
    from django.conf import settings

    worst_case = (settings.STRIPE_MAX_NETWORK_RETRIES + 1) * settings.STRIPE_TIMEOUT_SECONDS
    assert settings.STRIPE_TIMEOUT_SECONDS < 80                 # the SDK default
    assert worst_case < 60                                      # Dockerfile: gunicorn --timeout 60


def test_client_applies_the_configured_timeout_and_retries():
    with override_settings(STRIPE_TIMEOUT_SECONDS=7, STRIPE_MAX_NETWORK_RETRIES=1):
        stripe_client._get_stripe()
    assert stripe.default_http_client._timeout == 7
    assert stripe.max_network_retries == 1


def test_a_hung_stripe_gives_up_quickly_with_payment_unavailable(order, black_hole, monkeypatch):
    monkeypatch.setattr(stripe, "api_base", black_hole)
    with override_settings(STRIPE_TIMEOUT_SECONDS=1, STRIPE_MAX_NETWORK_RETRIES=0):
        started = time.monotonic()
        with pytest.raises(PaymentServiceUnavailable):
            stripe_client.create_payment_intent(order)
        assert time.monotonic() - started < 6        # old behaviour: blocked for 80 s


def test_a_hung_stripe_makes_cancel_report_retryable(black_hole, monkeypatch):
    monkeypatch.setattr(stripe, "api_base", black_hole)
    with override_settings(STRIPE_TIMEOUT_SECONDS=1, STRIPE_MAX_NETWORK_RETRIES=0):
        with pytest.raises(stripe_client.PaymentIntentNotCancellable) as exc:
            stripe_client.cancel_payment_intent("pi_x")
    assert exc.value.retryable is True
