"""Staff can hide a review only with a reason, and can never edit its text."""
import pytest
from django.contrib.auth.models import Group, User
from rest_framework.test import APIClient

from apps.catalog.models import Category, Product
from apps.reviews.models import Review


def client_for(group):
    user = User.objects.create_user(username=group, is_staff=True)
    user.groups.add(Group.objects.get_or_create(name=group)[0])
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_moderation():
    category = Category.objects.create(name="Anelli", slug="anelli")
    product = Product.objects.create(category=category, name="P", slug="p", base_price=1)
    author = User.objects.create_user(username="c", email="c@example.test")
    review = Review.objects.create(
        user=author, product=product, rating=1, title="T", body="B",
        is_approved=True, verified_purchase=True,
    )
    url = f"/api/admin/content/reviews/{review.pk}/"
    hide = {"visible": False, "hidden_reason": "spam"}
    assert APIClient().patch(url, hide, format="json").status_code == 401
    assert client_for("Viewer").patch(url, hide, format="json").status_code == 403
    manager = client_for("Manager")
    assert manager.get("/api/admin/content/reviews/").data["count"] == 1
    assert manager.patch(url, {"visible": False}, format="json").status_code == 400
    assert manager.patch(url, {**hide, "hidden_reason": "bad rating"}, format="json").status_code == 400
    assert manager.patch(url, {**hide, "rating": 5, "body": "edited"}, format="json").status_code == 200
    review.refresh_from_db()
    assert (review.is_approved, review.rating, review.body) == (False, 1, "B")
    assert APIClient().get("/api/reviews/").data["summary"]["count"] == 0
    shown = manager.patch(url, {"visible": True}, format="json")
    assert shown.status_code == 200 and shown.data["hidden_reason"] == ""
    assert manager.delete(url).status_code == 405
