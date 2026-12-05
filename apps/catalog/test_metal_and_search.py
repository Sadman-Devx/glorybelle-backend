"""The metal filter follows variants; search powers the header search box."""
import pytest
from rest_framework.test import APIClient

from apps.catalog.models import Category, Product, ProductVariant


def make(name, category, metal="gold", price=500, variants=()):
    product = Product.objects.create(
        name=name, slug=name.lower().replace(" ", "-"), category=category,
        metal=metal, base_price=price, description="",
    )
    for index, (variant_metal, variant_price, active) in enumerate(variants):
        ProductVariant.objects.create(
            product=product, metal=variant_metal, size=str(index),
            sku=f"{product.slug}-{index}", price_override=variant_price,
            stock_quantity=1, is_active=active,
        )
    return product


@pytest.fixture
def shop(db):
    rings = Category.objects.create(name="Anelli", slug="anelli")
    chains = Category.objects.create(name="Collane", slug="collane")
    make("Fede Doppia", rings, "silver", 100, [("silver", 100, True), ("gold", 900, True)])
    make("Solitario", rings, "gold", 500)
    make("Catena", chains, "gold", 300, [("silver", 120, True), ("rose", 800, False)])


def listing(query):
    response = APIClient().get(f"/api/products/?{query}")
    assert response.status_code == 200, response.data
    return {item["name"]: item for item in response.data["results"]}


def test_metal_filter_follows_active_variants(shop):
    assert set(listing("metal=gold")) == {"Fede Doppia", "Solitario"}
    assert set(listing("metal=silver")) == {"Fede Doppia", "Catena"}
    assert listing("metal=rose") == {}  # the only rose variant is inactive


def test_price_and_label_refer_to_the_selected_metal(shop):
    gold = listing("metal=gold")["Fede Doppia"]
    assert gold["min_price"] == "900.00" and gold["metal"] == "gold"
    assert gold["price_range"] == {"min": "900.00", "max": "900.00"}
    plain = listing("")["Fede Doppia"]
    assert plain["min_price"] == "100.00" and plain["metal"] == "silver"
    assert set(listing("metal=gold&max_price=600")) == {"Solitario"}
    ordered = APIClient().get("/api/products/?metal=gold&ordering=base_price").data["results"]
    assert [item["name"] for item in ordered] == ["Solitario", "Fede Doppia"]


def test_detail_ignores_metal_for_prices(shop):
    client = APIClient()
    assert client.get("/api/products/fede-doppia/?metal=gold").status_code == 200
    assert client.get("/api/products/fede-doppia/").data["base_price"] == "100.00"


def test_facets_list_variant_metals(shop):
    rows = APIClient().get("/api/products/facets/").data
    found = {(r["category"], r["metal"]): r for r in rows}
    assert set(found) == {("anelli", "gold"), ("anelli", "silver"), ("collane", "silver")}
    assert found["anelli", "gold"]["count"] == 2
    assert found["anelli", "gold"]["min_price"] == "500.00"
    assert found["anelli", "gold"]["max_price"] == "900.00"


def test_search_by_name_category_and_with_filters(shop):
    assert set(listing("search=solit")) == {"Solitario"}
    assert set(listing("search=collane")) == {"Catena"}
    assert set(listing("search=anelli&metal=silver")) == {"Fede Doppia"}
    assert listing("search=inesistente") == {}
