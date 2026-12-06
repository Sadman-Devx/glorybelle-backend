"""Who may review a product."""
from apps.orders.models import OrderItem

from .models import Review

# The customer has received (or is receiving) the jewel. "refunded" stays in the
# list so that someone who sent it back can still say why.
REVIEWABLE_ORDER_STATUSES = ("shipped", "delivered", "refunded")


def has_purchased(user, product) -> bool:
    return OrderItem.objects.filter(
        order__user=user,
        order__status__in=REVIEWABLE_ORDER_STATUSES,
        variant__product=product,
    ).exists()


def review_block(user, product) -> str | None:
    """``None`` when the user may write a review, else the reason."""
    if Review.objects.filter(user=user, product=product).exists():
        return "already_reviewed"
    if not has_purchased(user, product):
        return "not_purchased"
    return None
