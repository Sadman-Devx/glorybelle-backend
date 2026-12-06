"""
GLORYBELLE — Review URL Configuration.
"""
from django.urls import path

from .views import (
    ProductReviewCreateView,
    ProductReviewEligibilityView,
    ProductReviewListView,
    ReviewHighlightsView,
    ReviewListView,
)

urlpatterns = [
    path("reviews/", ReviewListView.as_view(), name="reviews"),
    path("reviews/highlights/", ReviewHighlightsView.as_view(), name="review-highlights"),
    path(
        "products/<slug:product_slug>/reviews/eligibility/",
        ProductReviewEligibilityView.as_view(),
        name="product-review-eligibility",
    ),
    path(
        "products/<slug:product_slug>/reviews/",
        ProductReviewListView.as_view(),
        name="product-reviews",
    ),
    path(
        "products/<slug:product_slug>/reviews/create/",
        ProductReviewCreateView.as_view(),
        name="product-review-create",
    ),
]
