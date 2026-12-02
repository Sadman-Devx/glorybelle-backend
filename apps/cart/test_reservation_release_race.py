"""
release_expired_reservations vs. a concurrent release of the SAME reservation.

The task used to read the expired reservations as full objects, then lock the variant and
decrement reserved_quantity without re-checking that the reservation was still active. If the
payment webhook (or a cart operation) had released it in between, the stock was released twice
and other customers' reservations were silently freed -> overselling.
"""
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.db.models import F
from django.utils import timezone

from apps.cart import services
from apps.cart.models import Cart, StockReservation
from apps.cart.tasks import release_expired_reservations
from apps.catalog.models import Category, Product, ProductVariant

pytestmark = pytest.mark.django_db


@pytest.fixture
def scenario(db):
    cat = Category.objects.create(name="C", slug="c-race")
    prod = Product.objects.create(category=cat, name="P", slug="p-race", base_price="10.00", metal="gold")
    variant = ProductVariant.objects.create(product=prod, metal="gold", size="1", sku="RACE-1", stock_quantity=20)
    expired_cart = Cart.objects.create(session_key="gt_" + "a" * 32)
    live_cart = Cart.objects.create(session_key="gt_" + "b" * 32)
    services.add_to_cart(expired_cart, variant.id, quantity=2)
    services.add_to_cart(live_cart, variant.id, quantity=3)
    expired = StockReservation.objects.get(cart_item__cart=expired_cart)
    live = StockReservation.objects.get(cart_item__cart=live_cart)
    StockReservation.objects.filter(pk=expired.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
    variant.refresh_from_db()
    assert variant.reserved_quantity == 5
    return variant, expired, live


def _released_by_someone_else(variant, reservation):
    """What the payment webhook does: deactivate the reservation and give its units back."""
    StockReservation.objects.filter(pk=reservation.pk).update(is_active=False)
    ProductVariant.objects.filter(pk=variant.pk).update(reserved_quantity=F("reserved_quantity") - reservation.quantity)


def test_expired_reservation_is_released_once(scenario):
    variant, expired, live = scenario
    assert release_expired_reservations() == 1
    variant.refresh_from_db(); expired.refresh_from_db(); live.refresh_from_db()
    assert variant.reserved_quantity == 3            # only the live customer's 3 units remain reserved
    assert expired.is_active is False and live.is_active is True


def test_running_again_is_a_no_op(scenario):
    variant, *_ = scenario
    release_expired_reservations()
    assert release_expired_reservations() == 0
    variant.refresh_from_db()
    assert variant.reserved_quantity == 3


def test_reservation_released_by_a_webhook_in_between_is_not_released_twice(scenario):
    variant, expired, live = scenario
    real = ProductVariant.objects.select_for_update

    def webhook_wins_the_race(*args, **kwargs):
        # runs exactly when the task asks for the variant lock — i.e. AFTER it listed the expired
        # reservations and BEFORE it processes this one
        _released_by_someone_else(variant, expired)
        return real(*args, **kwargs)

    with patch.object(ProductVariant.objects, "select_for_update", side_effect=webhook_wins_the_race):
        released = release_expired_reservations()

    variant.refresh_from_db(); live.refresh_from_db()
    assert released == 0                              # nothing left for the task to release
    assert variant.reserved_quantity == 3             # the live customer's 3 units are STILL reserved
    assert live.is_active is True                     # (old code freed them -> 1, allowing oversell)
