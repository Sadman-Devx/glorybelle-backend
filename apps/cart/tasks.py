"""
GLORYBELLE — Cart Celery Tasks.

Per architecture.md: expired stock reservation cleanup runs every 60s via Celery beat.
Per rule.md: select_for_update blocks should do minimum work and commit.
"""
import logging

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import ProductVariant

from .models import StockReservation

logger = logging.getLogger(__name__)


@shared_task(name="apps.cart.tasks.release_expired_reservations")
def release_expired_reservations():
    """
    Release expired stock reservations.

    Runs every 60 seconds via Celery beat (configured in config/celery.py).

    Flow:
    1. Find all active reservations where expires_at < now
    2. For each, within a transaction:
       a. Lock the variant row (select_for_update)
       b. Re-read the reservation under the lock; skip it if it is no longer active
       c. Decrement reserved_quantity
       d. Deactivate the reservation
    """
    now = timezone.now()
    # Only the ids are read here. Everything else is re-read UNDER THE LOCK below: the list
    # is a snapshot, and the payment webhook / cart operations may have released the very
    # same reservation (and already decremented reserved_quantity) before we get to it.
    expired_ids = list(
        StockReservation.objects.filter(is_active=True, expires_at__lt=now)
        .order_by("pk")
        .values_list("pk", "variant_id")
    )

    count = 0
    for reservation_id, variant_id in expired_ids:
        with transaction.atomic():
            # Same lock order as the webhook / cart services: variant first, then reservation
            variant = ProductVariant.objects.select_for_update().get(id=variant_id)
            reservation = (
                StockReservation.objects.select_for_update()
                .filter(pk=reservation_id, is_active=True, expires_at__lt=now)
                .first()
            )
            if reservation is None:
                continue  # already released by someone else — decrementing again would free stock that is not ours

            variant.reserved_quantity = max(
                0, variant.reserved_quantity - reservation.quantity
            )
            variant.save(update_fields=["reserved_quantity"])

            reservation.is_active = False
            reservation.save(update_fields=["is_active"])
            count += 1

    if count > 0:
        logger.info("Released %d expired stock reservation(s)", count)

    return count
