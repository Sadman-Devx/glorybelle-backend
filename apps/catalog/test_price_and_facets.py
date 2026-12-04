"""Price range / price sorting use the shown price; facets list what is available."""
import pytest
from django.urls import reverse

from apps.catalog.models import Category, Product, ProductVariant


@pytest.fixture
def catalog(db):
    rings = Category.objects.create(name="Anelli", slug="anelli")
    Category.objects.create(name="Bracciali", slug="bracciali")

    def make(slug, price, **extra):
        return Product.objects.create(
            category=rings, name=slug, slug=slug, base_price=price, **extra
        )

    # Shown price 99 (variant override), base price 500.
    cheap = make("cheap-variant", "500.00", metal="gold")
    ProductVariant.objects.create(
        product=cheap, metal="gold", size="52", sku="A", price_override="99.00"
    )
    ProductVariant.objects.create(product=cheap, metal="gold", size="54", sku="B")
    # An inactive variant must not lower the price.
    mid = make("mid", "300.00", metal="gold")
    ProductVariant.objects.create(
        product=mid, metal="gold", size="52", sku="C",
        price_override="1.00", is_active=False,
    )
    make("dear", "900.00", metal="silver", gem="diamond")
    make("hidden", "50.00", metal="rose", is_active=False)


def slugs(api_client, **params):
    response = api_client.get(reverse("product-list"), params)
    assert response.status_code == 200
    return [item["slug"] for item in response.data["results"]]


@pytest.mark.django_db
class TestPrice:
    def test_range_uses_shown_price(self, api_client, catalog):
        assert slugs(api_client, max_price=100) == ["cheap-variant"]
        assert slugs(api_client, min_price=250, max_price=400) == ["mid"]

    def test_bounds_are_inclusive(self, api_client, catalog):
        assert slugs(api_client, min_price=300, max_price=300) == ["mid"]

    def test_sort_both_directions(self, api_client, catalog):
        low_to_high = ["cheap-variant", "mid", "dear"]
        assert slugs(api_client, ordering="base_price") == low_to_high
        assert slugs(api_client, ordering="-base_price") == low_to_high[::-1]

    def test_range_is_part_of_cache_key(self, api_client, catalog):
        assert len(slugs(api_client)) == 3
        assert slugs(api_client, min_price=800) == ["dear"]


@pytest.mark.django_db
class TestFacets:
    def test_lists_only_available_combinations(self, api_client, catalog):
        response = api_client.get(reverse("product-facets"))
        assert response.status_code == 200
        assert response.data == [
            {"category": "anelli", "metal": "gold", "gem": "none", "count": 2,
             "min_price": "99.00", "max_price": "300.00"},
            {"category": "anelli", "metal": "silver", "gem": "diamond", "count": 1,
             "min_price": "900.00", "max_price": "900.00"},
        ]

    def test_updates_when_a_product_is_published(self, api_client, catalog):
        url = reverse("product-facets")
        assert "rose" not in {row["metal"] for row in api_client.get(url).data}
        product = Product.objects.get(slug="hidden")
        product.is_active = True
        product.save()
        assert "rose" in {row["metal"] for row in api_client.get(url).data}
