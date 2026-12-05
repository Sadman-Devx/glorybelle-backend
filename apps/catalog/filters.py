"""
GLORYBELLE — Catalog Filters.

django-filter FilterSet: category, metal, gem, price range.
Per roadmap Day 3: GET /api/products/?category=anelli&metal=argento
"""
import django_filters
from django.db.models import DecimalField, Exists, Min, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from rest_framework.filters import OrderingFilter

from .models import Product, ProductVariant


def active_variants():
    return ProductVariant.objects.filter(product=OuterRef("pk"), is_active=True)


def in_metal(queryset, metal):
    """
    Products that can be bought in ``metal``: one of their active variants has
    it. A product without active variants counts under its default metal.
    """
    return queryset.filter(
        Q(Exists(active_variants().filter(metal=metal)))
        | Q(~Exists(active_variants()), metal=metal)
    )


def with_effective_price(queryset, metal=None):
    """
    Annotate ``effective_price``: the price the shop card shows.

    That is the cheapest active variant (its override, else the base price) —
    of ``metal`` only, when one is selected — or the base price when there is no
    such variant. Price filtering and
    price sorting must use this value, otherwise a card can show a price that is
    outside the range the customer selected.
    """
    variants = active_variants()
    if metal:
        variants = variants.filter(metal=metal)
    cheapest_variant = (
        variants.values("product")
        .annotate(low=Min(Coalesce("price_override", "product__base_price")))
        .values("low")
    )
    return queryset.annotate(
        effective_price=Coalesce(
            Subquery(cheapest_variant),
            "base_price",
            output_field=DecimalField(max_digits=10, decimal_places=2),
        )
    )


class CatalogOrderingFilter(OrderingFilter):
    """
    ``?ordering=base_price`` (the public parameter) sorts by the shown price.
    A primary-key tie-breaker keeps pagination stable when values are equal.
    """

    def get_ordering(self, request, queryset, view):
        ordering = super().get_ordering(request, queryset, view) or []
        mapped = [
            term.replace("base_price", "effective_price") for term in ordering
        ]
        return [*mapped, "-pk"]


class ProductFilter(django_filters.FilterSet):
    """
    Filterable product listing.

    Supports:
      - category (by slug): ?category=anelli
      - metal: ?metal=gold
      - gem: ?gem=diamond
      - min_price / max_price: ?min_price=50&max_price=200
      - featured: ?featured=true
    """

    category = django_filters.CharFilter(
        field_name="category__slug",
        lookup_expr="exact",
        label="Categoria (slug)",
    )
    metal = django_filters.CharFilter(method="filter_metal", label="Metallo")
    gem = django_filters.CharFilter(
        field_name="gem",
        lookup_expr="exact",
        label="Pietra",
    )
    min_price = django_filters.NumberFilter(
        field_name="effective_price",
        lookup_expr="gte",
        label="Prezzo minimo",
    )
    max_price = django_filters.NumberFilter(
        field_name="effective_price",
        lookup_expr="lte",
        label="Prezzo massimo",
    )
    featured = django_filters.BooleanFilter(
        field_name="is_featured",
        label="In evidenza",
    )

    def filter_metal(self, queryset, name, value):
        return in_metal(queryset, value)

    class Meta:
        model = Product
        fields = ["category", "metal", "gem", "min_price", "max_price", "featured"]
