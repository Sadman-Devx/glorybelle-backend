"""
GLORYBELLE — Review Views.

Verified buyers publish immediately. Every visible review is listed, whatever
its rating; only the home page shows a (labelled) selection of recent good ones.
"""
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Product

from .models import Review
from .serializers import ReviewCreateSerializer, ReviewSerializer
from .services import review_block

HIGHLIGHT_COUNT = 3
HIGHLIGHT_MIN_RATING = 4

BLOCK_MESSAGES = {
    "already_reviewed": ("duplicate_review", "Hai già recensito questo prodotto.", 409),
    "not_purchased": (
        "not_a_buyer",
        "Puoi recensire un gioiello dopo la spedizione del tuo ordine.",
        403,
    ),
}


def visible_reviews():
    return (
        Review.objects.filter(is_approved=True, product__is_active=True)
        .select_related("user", "product")
        .order_by("-created_at", "-pk")
    )


def summary_of(queryset):
    """Plain arithmetic mean of every visible review."""
    result = queryset.order_by().aggregate(count=Count("pk"), average=Avg("rating"))
    average = result["average"]
    return {
        "count": result["count"],
        "average": None if average is None else round(float(average), 1),
    }


class _SummaryListView(generics.ListAPIView):
    serializer_class = ReviewSerializer
    permission_classes = [AllowAny]

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        response.data["summary"] = summary_of(self.get_queryset())
        return response


class ReviewListView(_SummaryListView):
    """GET /api/reviews/ — every visible review."""

    def get_queryset(self):
        return visible_reviews()


class ProductReviewListView(_SummaryListView):
    """GET /api/products/{slug}/reviews/"""

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        return visible_reviews().filter(product__slug=self.kwargs["product_slug"])


class ReviewHighlightsView(APIView):
    """GET /api/reviews/highlights/ — latest good reviews for the home page."""

    permission_classes = [AllowAny]

    @extend_schema(
        responses=inline_serializer(
            name="ReviewHighlights",
            fields={
                "results": ReviewSerializer(many=True),
                "summary": serializers.DictField(),
            },
        )
    )
    def get(self, request):
        latest = visible_reviews().filter(
            verified_purchase=True, rating__gte=HIGHLIGHT_MIN_RATING
        )[:HIGHLIGHT_COUNT]
        return Response(
            {
                "results": ReviewSerializer(latest, many=True).data,
                "summary": summary_of(visible_reviews()),
            }
        )


class ProductReviewEligibilityView(APIView):
    """GET /api/products/{slug}/reviews/eligibility/"""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses=inline_serializer(
            name="ReviewEligibility",
            fields={
                "can_review": serializers.BooleanField(),
                "reason": serializers.CharField(allow_null=True),
            },
        )
    )
    def get(self, request, product_slug):
        product = generics.get_object_or_404(Product, slug=product_slug, is_active=True)
        reason = review_block(request.user, product)
        return Response({"can_review": reason is None, "reason": reason})


class ProductReviewCreateView(generics.CreateAPIView):
    """
    POST /api/products/{slug}/reviews/create/

    Only for customers who bought the product; published immediately.
    """

    serializer_class = ReviewCreateSerializer
    permission_classes = [IsAuthenticated]

    def create(self, request, *args, **kwargs):
        slug = self.kwargs["product_slug"]

        try:
            product = Product.objects.get(slug=slug, is_active=True)
        except Product.DoesNotExist:
            return self._error("not_found", "Prodotto non trovato.", 404)

        reason = review_block(request.user, product)
        if reason:
            return self._error(*BLOCK_MESSAGES[reason])

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                serializer.save(
                    user=request.user,
                    product=product,
                    is_approved=True,
                    verified_purchase=True,
                )
        except IntegrityError:  # two submissions at the same moment
            return self._error(*BLOCK_MESSAGES["already_reviewed"])

        return Response(
            {
                "message": "Grazie per la tua recensione! È già pubblicata.",
                "review": ReviewSerializer(serializer.instance).data,
            },
            status=status.HTTP_201_CREATED,
        )

    @staticmethod
    def _error(code, detail, status_code):
        return Response({"error": {"code": code, "detail": detail}}, status=status_code)
