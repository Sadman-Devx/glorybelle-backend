"""Moderation of customer reviews: hide (with a reason) or show again."""
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, generics, serializers

from apps.reviews.models import Review

from .authentication import AdminJWTAuthentication
from .pagination import AdminPagination
from .permissions import IsAdminReaderManagerWriter


class AdminReviewSerializer(serializers.ModelSerializer):
    """Staff can change visibility only — never what the customer wrote."""

    visible = serializers.BooleanField(source="is_approved")
    product_name = serializers.CharField(source="product.name", read_only=True)
    customer = serializers.CharField(source="user.email", read_only=True)

    class Meta:
        model = Review
        fields = (
            "id", "product_name", "customer", "rating", "title", "body",
            "verified_purchase", "visible", "hidden_reason", "created_at",
        )
        read_only_fields = (
            "id", "rating", "title", "body", "verified_purchase", "created_at",
        )

    def validate(self, attrs):
        visible = attrs.get("is_approved", self.instance.is_approved)
        if visible:
            attrs["hidden_reason"] = ""
        elif not attrs.get("hidden_reason", self.instance.hidden_reason):
            raise serializers.ValidationError(
                {"hidden_reason": "Indica il motivo per nascondere la recensione."}
            )
        return attrs


class _AdminReviewMixin:
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [IsAdminReaderManagerWriter]
    serializer_class = AdminReviewSerializer

    def get_queryset(self):
        return Review.objects.select_related("product", "user").order_by(
            "-created_at", "-pk"
        )


class AdminReviewListView(_AdminReviewMixin, generics.ListAPIView):
    pagination_class = AdminPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ["rating", "is_approved"]
    search_fields = ["title", "body", "product__name", "user__email"]


class AdminReviewDetailView(_AdminReviewMixin, generics.UpdateAPIView):
    http_method_names = ["patch", "options"]
