"""
GLORYBELLE — Review Tests.
"""
import pytest

from apps.catalog.models import Category, Product, ProductVariant
from apps.orders.models import Order, OrderItem
from apps.reviews.models import Review


@pytest.fixture
def category(db):
    return Category.objects.create(name="Anelli", slug="anelli-rev-test")


@pytest.fixture
def product(category):
    return Product.objects.create(
        category=category,
        name="Review Test Ring",
        slug="review-test-ring",
        base_price="149.00",
    )


def buy(user, product, status="delivered"):
    variant = ProductVariant.objects.create(
        product=product, metal="gold", size=status, sku=f"{product.slug}-{user.pk}-{status}",
        stock_quantity=1,
    )
    order = Order.objects.create(
        order_number=f"T-{variant.pk}", user=user, email="buyer@example.test", status=status,
        shipping_first_name="A", shipping_last_name="B", shipping_line1="Via 1",
        shipping_city="Roma", shipping_province="RM", shipping_postal_code="00100",
        subtotal=149, total=149,
    )
    OrderItem.objects.create(
        order=order, variant=variant, product_name=product.name, variant_metal="gold",
        variant_metal_display="Oro", variant_size=status, sku=variant.sku,
        unit_price=149, quantity=1, line_total=149,
    )


@pytest.mark.django_db
class TestReviewAPI:
    def test_list_approved_reviews(self, api_client, user, product):
        Review.objects.create(
            user=user,
            product=product,
            rating=5,
            title="Bellissimo",
            body="Un anello perfetto.",
            is_approved=True,
        )
        Review.objects.create(
            user=user,
            product=Product.objects.create(
                category=product.category,
                name="Other Ring",
                slug="other-ring",
                base_price="99.00",
            ),
            rating=3,
            title="Pending",
            body="Not yet approved.",
            is_approved=False,
        )

        response = api_client.get(
            f"/api/products/{product.slug}/reviews/"
        )
        assert response.status_code == 200
        assert len(response.data["results"]) == 1
        assert response.data["results"][0]["title"] == "Bellissimo"

    def test_create_review(self, authenticated_client, user, product):
        buy(user, product)
        response = authenticated_client.post(
            f"/api/products/{product.slug}/reviews/create/",
            {
                "rating": 5,
                "title": "Eccezionale",
                "body": "La qualità è straordinaria.",
            },
            format="json",
        )
        assert response.status_code == 201

        # A verified buyer is published at once
        review = Review.objects.get(product=product)
        assert review.is_approved and review.verified_purchase

    def test_cannot_review_twice(self, authenticated_client, user, product):
        Review.objects.create(
            user=user,
            product=product,
            rating=4,
            title="Primo",
            body="First review.",
        )

        response = authenticated_client.post(
            f"/api/products/{product.slug}/reviews/create/",
            {
                "rating": 5,
                "title": "Secondo",
                "body": "Second review.",
            },
            format="json",
        )
        assert response.status_code == 409

    def test_review_requires_auth(self, api_client, product):
        response = api_client.post(
            f"/api/products/{product.slug}/reviews/create/",
            {
                "rating": 5,
                "title": "Test",
                "body": "Test body.",
            },
            format="json",
        )
        assert response.status_code == 401

    @pytest.mark.parametrize("status", ["pending", "paid", "cancelled"])
    def test_only_shipped_orders_allow_a_review(
        self, authenticated_client, user, product, status
    ):
        buy(user, product, status)
        url = f"/api/products/{product.slug}/reviews/"
        assert authenticated_client.get(url + "eligibility/").data == {
            "can_review": False, "reason": "not_purchased",
        }
        response = authenticated_client.post(
            url + "create/", {"rating": 5, "title": "T", "body": "B"}, format="json"
        )
        assert response.status_code == 403
        assert not Review.objects.exists()

    def test_bad_review_is_published_and_counted(
        self, api_client, authenticated_client, user, product
    ):
        user.first_name, user.last_name = "Anna", "rossi"
        user.save()
        buy(user, product, "shipped")
        url = f"/api/products/{product.slug}/reviews/"
        assert authenticated_client.get(url + "eligibility/").data["can_review"]
        authenticated_client.post(
            url + "create/", {"rating": 1, "title": "No", "body": "Male"}, format="json"
        )
        listed = api_client.get(url).data
        assert listed["results"][0]["author"] == "Anna R."
        assert "username" not in listed["results"][0]
        assert listed["summary"] == {"count": 1, "average": 1.0}
        # ...but the home page only picks good ones.
        home = api_client.get("/api/reviews/highlights/").data
        assert home["results"] == [] and home["summary"]["count"] == 1

    def test_highlights_are_the_latest_three_good_verified(self, api_client, user, product):
        for index, (rating, verified, visible) in enumerate(
            [(5, True, True), (4, True, True), (5, True, True), (4, True, True),
             (3, True, True), (5, False, True), (5, True, False)]
        ):
            item = Product.objects.create(
                category=product.category, name=f"P{index}", slug=f"p-{index}", base_price=1
            )
            Review.objects.create(
                user=user, product=item, rating=rating, title=str(index), body="x",
                verified_purchase=verified, is_approved=visible,
            )
        data = api_client.get("/api/reviews/highlights/").data
        assert [r["title"] for r in data["results"]] == ["3", "2", "1"]
        everything = api_client.get("/api/reviews/").data
        assert everything["summary"]["count"] == 6
