"""
GLORYBELLE — Catalog Signals.

Cache invalidation on Product/Category save/delete.
Per rule.md: signals are acceptable for side effects like cache invalidation,
but NOT for core transactional logic.
"""
from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from core.cache import (
    PRODUCT_DETAIL_PREFIX,
    invalidate_category_cache,
    invalidate_product_cache,
    make_cache_key,
)

from .models import Category, Product, ProductImage, ProductVariant

# Fields that cart reservations touch on every add-to-cart / release. Saving
# only these must NOT wipe the whole catalog cache, otherwise every cart action
# throws away every cached shop page.
_RESERVATION_ONLY_FIELDS = frozenset({"reserved_quantity", "updated_at"})


@receiver([post_save, post_delete], sender=Product)
def invalidate_product_on_change(sender, instance, **kwargs):
    """Clear product cache when any product is created/updated/deleted."""
    invalidate_product_cache()


@receiver([post_save, post_delete], sender=ProductVariant)
def invalidate_product_on_variant_change(sender, instance, **kwargs):
    """
    Clear product cache when a variant changes (stock, price, etc.).

    Cart reservations (`save(update_fields=["reserved_quantity"])`) only drop
    that one product's detail entry, so the product page keeps showing accurate
    availability. Cached list pages may show availability up to the list TTL
    (5 min) late; add-to-cart and checkout always re-check stock under a row
    lock, so this can never oversell.
    """
    update_fields = kwargs.get("update_fields")
    if (
        kwargs.get("signal") is post_save
        and update_fields
        and set(update_fields) <= _RESERVATION_ONLY_FIELDS
    ):
        slug = Product.objects.filter(pk=instance.product_id).values_list(
            "slug", flat=True
        ).first()
        if slug:
            cache.delete(make_cache_key(PRODUCT_DETAIL_PREFIX, slug=slug))
        return
    invalidate_product_cache()


@receiver([post_save, post_delete], sender=ProductImage)
def invalidate_product_on_image_change(sender, instance, **kwargs):
    """Clear product cache when its gallery changes."""
    invalidate_product_cache()


@receiver([post_save, post_delete], sender=Category)
def invalidate_category_on_change(sender, instance, **kwargs):
    """Clear category cache when any category is created/updated/deleted."""
    invalidate_category_cache()
    # Also invalidate products since they include category data
    invalidate_product_cache()
