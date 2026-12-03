"""
Shop-list performance + caching contract.

* The list endpoints must run a constant number of queries however many products
  are on the page (no N+1).
* Cart reservations must not throw away the cached shop pages.
* Public catalog GETs are gzip-able / briefly cacheable; nothing else is.
"""
import gzip
import json

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.catalog.models import (
    Category,
    MediaAsset,
    Product,
    ProductImage,
    ProductVariant,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _media_base(settings):
    settings.ADMIN_MEDIA_PUBLIC_BASE_URL = "https://media.example.com"


@pytest.fixture
def category():
    return Category.objects.create(name="Anelli", slug="anelli-perf")


def _make_product(category, i, *, with_image=True):
    product = Product.objects.create(
        category=category,
        name=f"Anello {i}",
        slug=f"anello-perf-{i}",
        base_price="100.00",
        metal="gold",
    )
    ProductVariant.objects.create(
        product=product, metal="gold", size="52", sku=f"PERF-G-{i}",
        stock_quantity=5, price_override="90.00",
    )
    ProductVariant.objects.create(
        product=product, metal="silver", size="52", sku=f"PERF-S-{i}",
        stock_quantity=3, reserved_quantity=3,  # fully reserved -> unavailable
    )
    ProductVariant.objects.create(
        product=product, metal="rose", size="52", sku=f"PERF-R-{i}",
        stock_quantity=4, is_active=False,
    )
    if with_image:
        asset = MediaAsset.objects.create(
            object_key_400=f"p{i}/img-400.webp",
            object_key_800=f"p{i}/img-800.webp",
            object_key_1600=f"p{i}/img-1600.webp",
            original_size_bytes=1000, width=1600, height=1600,
        )
        ProductImage.objects.create(
            product=product, media_asset=asset, is_primary=True, sort_order=0
        )
    return product


def _list_query_count(client, url):
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200
    return len(ctx.captured_queries)


def test_product_list_query_count_is_constant(category):
    client = APIClient()
    for i in range(2):
        _make_product(category, i)
    small = _list_query_count(client, "/api/products/?page_size=8")

    from django.core.cache import cache
    cache.clear()
    for i in range(2, 9):
        _make_product(category, i)
    cache.clear()
    large = _list_query_count(client, "/api/products/?page_size=8")

    assert large == small


def test_category_list_query_count_is_constant():
    client = APIClient()
    Category.objects.create(name="Uno", slug="uno-perf")
    small = _list_query_count(client, "/api/categories/")

    from django.core.cache import cache
    cache.clear()
    for i in range(5):
        c = Category.objects.create(name=f"Cat {i}", slug=f"cat-perf-{i}")
        Product.objects.create(category=c, name=f"X{i}", slug=f"x-perf-{i}", base_price="1.00")
    cache.clear()
    large = _list_query_count(client, "/api/categories/")

    assert large == small


def test_product_list_payload(category):
    _make_product(category, 1)
    data = APIClient().get("/api/products/").data["results"][0]

    assert data["min_price"] == "90.00"                      # active variant override
    assert data["price_range"] == {"min": "90.00", "max": "100.00"}
    # Labels follow the active language, so compare with the model's own choices.
    assert data["metal_display"] == str(dict(Product.METAL_CHOICES)["gold"])
    assert data["gem_display"] == str(dict(Product.GEM_CHOICES)["none"])
    assert data["available_metals"] == ["gold"]              # silver fully reserved, rose inactive
    assert data["primary_image"] == "https://media.example.com/p1/img-400.webp"


def test_category_product_count_counts_only_active_products(category):
    _make_product(category, 1)
    _make_product(category, 2)
    Product.objects.filter(slug="anello-perf-2").update(is_active=False)

    results = APIClient().get("/api/categories/").data["results"]
    assert [c["product_count"] for c in results if c["slug"] == "anelli-perf"] == [1]


def test_reservation_save_keeps_list_cache_but_refreshes_detail(category):
    product = _make_product(category, 1)
    variant = product.variants.get(metal="gold")
    client = APIClient()

    assert client.get("/api/products/").data["results"][0]["name"] == "Anello 1"
    assert client.get("/api/products/anello-perf-1/").status_code == 200
    # Change the row WITHOUT firing signals, so only a cache hit can show old data.
    Product.objects.filter(pk=product.pk).update(name="Renamed")

    variant.reserved_quantity = 2
    variant.save(update_fields=["reserved_quantity"])          # cart reservation

    assert client.get("/api/products/").data["results"][0]["name"] == "Anello 1"  # still cached
    detail = client.get("/api/products/anello-perf-1/").data
    assert detail["name"] == "Renamed"                         # detail entry was dropped
    gold = next(v for v in detail["variants"] if v["metal"] == "gold")
    assert gold["available_stock"] == 3


def test_real_variant_edit_still_invalidates_list_cache(category):
    product = _make_product(category, 1)
    variant = product.variants.get(metal="gold")
    client = APIClient()

    assert client.get("/api/products/").data["results"][0]["name"] == "Anello 1"
    Product.objects.filter(pk=product.pk).update(name="Renamed")

    variant.stock_quantity = 9
    variant.save()                                             # admin edit

    assert client.get("/api/products/").data["results"][0]["name"] == "Renamed"


def test_public_catalog_is_gzipped_and_briefly_cacheable(category):
    for i in range(4):
        _make_product(category, i)
    response = APIClient().get("/api/products/", HTTP_ACCEPT_ENCODING="gzip")

    assert response["Content-Encoding"] == "gzip"
    assert "Accept-Encoding" in response["Vary"]
    cache_control = response["Cache-Control"]
    assert "public" in cache_control and "max-age=60" in cache_control
    body = json.loads(gzip.decompress(response.content))
    assert len(body["results"]) == 4


def test_authenticated_catalog_request_is_not_publicly_cacheable(category):
    _make_product(category, 1)
    response = APIClient().get("/api/products/", HTTP_AUTHORIZATION="Bearer abc")
    assert "public" not in response.get("Cache-Control", "")


def test_non_catalog_endpoints_are_not_publicly_cached(client):
    response = client.get("/api/cart/")
    assert "public" not in response.get("Cache-Control", "")
    assert response.get("Content-Encoding") != "gzip"
