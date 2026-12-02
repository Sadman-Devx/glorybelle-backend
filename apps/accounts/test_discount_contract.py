"""GET /api/accounts/first-purchase-discount/ — documented response contract."""
from decimal import Decimal

import pytest
from django.test import override_settings

pytestmark = pytest.mark.django_db
URL = "/api/accounts/first-purchase-discount/"


def test_percent_is_the_documented_string_not_a_float(api_client):
    r = api_client.get(URL)
    assert r.status_code == 200
    assert r.json()["percent"] == "10.00"                 # was the JSON number 10.0
    assert isinstance(r.json()["percent"], str)


def test_same_contract_for_a_signed_in_customer(authenticated_client):
    body = authenticated_client.get(URL).json()
    assert body["percent"] == "10.00" and body["eligible"] is True


@override_settings(FIRST_PURCHASE_DISCOUNT_PERCENT=Decimal("12.50"))
def test_percent_and_message_follow_the_configured_value(api_client, authenticated_client):
    guest = api_client.get(URL).json()
    assert guest["percent"] == "12.50" and "12.5%" in guest["message"]
    assert "12.5%" in authenticated_client.get(URL).json()["message"]


@override_settings(FIRST_PURCHASE_DISCOUNT_PERCENT=Decimal("10.00"))
def test_whole_percentages_have_no_trailing_zeros_in_the_message(api_client):
    message = api_client.get(URL).json()["message"]
    assert "10%" in message and "10.0" not in message


def test_review_create_docstring_documents_the_real_route():
    from django.urls import reverse

    from apps.reviews.views import ProductReviewCreateView

    route = reverse("product-review-create", kwargs={"product_slug": "x"})
    assert route.endswith("/products/x/reviews/create/")
    assert "/reviews/create/" in ProductReviewCreateView.__doc__
