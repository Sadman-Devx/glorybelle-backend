"""N+1 guard: the number of queries must not grow with the number of rows returned."""
import itertools

import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.cart.models import Cart, CartItem
from apps.catalog.models import Category, MediaAsset, Product, ProductImage, ProductVariant

_n = itertools.count(1)


@pytest.fixture(autouse=True)
def media_cdn(settings):
    settings.ADMIN_MEDIA_PUBLIC_BASE_URL = "https://cdn.example.test"


def make_product(category, with_images=True):
    i = next(_n)
    product = Product.objects.create(
        category=category, name=f"Anello {i}", slug=f"anello-{i}", base_price="100.00", metal="gold"
    )
    ProductVariant.objects.create(
        product=product, metal="gold", size="52", sku=f"G-{i}", stock_quantity=5, reserved_quantity=0
    )
    ProductVariant.objects.create(
        product=product, metal="silver", size="52", sku=f"S-{i}", stock_quantity=5, reserved_quantity=0
    )
    if with_images:
        for k in range(2):
            asset = MediaAsset.objects.create(
                object_key_400=f"a{i}{k}-4", object_key_800=f"a{i}{k}-8", object_key_1600=f"a{i}{k}-16",
                original_size_bytes=1, width=1, height=1,
            )
            ProductImage.objects.create(product=product, media_asset=asset, is_primary=(k == 0))
    return product


def queries(client, url):
    cache.clear()
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200, response.content
    return len(ctx)


@pytest.mark.django_db
@pytest.mark.parametrize("url", ["/api/products/", "/api/products/?metal=silver", "/api/products/featured/"])
def test_product_list_queries_do_not_grow(url):
    category = Category.objects.create(name="Anelli", slug="anelli")
    client = APIClient()
    for _ in range(2):
        Product.objects.filter(pk=make_product(category).pk).update(is_featured=True)
    few = queries(client, url)
    for _ in range(15):
        Product.objects.filter(pk=make_product(category).pk).update(is_featured=True)
    assert queries(client, url) == few


@pytest.mark.django_db
def test_cart_queries_do_not_grow_with_lines():
    category = Category.objects.create(name="Anelli", slug="anelli")
    user = User.objects.create_user("anna", "anna@example.test", "Pw#12345678x")
    client = APIClient()
    client.force_authenticate(user)
    cart = Cart.objects.create(user=user)

    def add(count):
        for _ in range(count):
            variant = make_product(category).variants.first()
            CartItem.objects.create(cart=cart, variant=variant, quantity=1)

    add(1)
    few = queries(client, "/api/cart/")
    add(8)
    assert queries(client, "/api/cart/") == few


@pytest.mark.django_db
def test_wishlist_queries_do_not_grow():
    from apps.wishlist.models import WishlistItem

    category = Category.objects.create(name="Anelli", slug="anelli")
    user = User.objects.create_user("luca", "luca@example.test", "Pw#12345678x")
    client = APIClient()
    client.force_authenticate(user)
    WishlistItem.objects.create(user=user, product=make_product(category))
    few = queries(client, "/api/wishlist/")
    for _ in range(8):
        WishlistItem.objects.create(user=user, product=make_product(category))
    assert queries(client, "/api/wishlist/") == few


@pytest.mark.django_db
@pytest.mark.parametrize("url", ["/api/reviews/", "/api/reviews/highlights/", "/api/products/{slug}/reviews/"])
def test_review_queries_do_not_grow(url):
    from apps.reviews.models import Review

    category = Category.objects.create(name="Anelli", slug="anelli")
    product = make_product(category)
    url = url.format(slug=product.slug)

    def add(count):
        for k in range(count):
            author = User.objects.create_user(f"u{next(_n)}", f"u{next(_n)}@example.test", "Pw#12345678x", first_name="Anna", last_name="Rossi")
            Review.objects.create(user=author, product=make_product(category), rating=5, title="Bello", body="Molto bello", is_approved=True)
            Review.objects.create(user=author, product=product, rating=4, title="Ok", body="Va bene", is_approved=True)

    client = APIClient()
    add(1)
    few = queries(client, url)
    add(8)
    assert queries(client, url) == few
