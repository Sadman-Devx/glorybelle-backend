"""
GLORYBELLE — Review Serializers.
"""
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    """Public review. Never exposes the username or e-mail address."""

    author = serializers.SerializerMethodField()
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_slug = serializers.CharField(source="product.slug", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id",
            "author",
            "rating",
            "title",
            "body",
            "verified_purchase",
            "product_name",
            "product_slug",
            "created_at",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.CharField())
    def get_author(self, review) -> str:
        """"Anna R." — first name and the initial of the surname."""
        first = review.user.first_name.strip()
        last = review.user.last_name.strip()
        if not first or "@" in first:
            return "Cliente"
        return f"{first} {last[0].upper()}." if last else first


class ReviewCreateSerializer(serializers.ModelSerializer):
    """Input for creating a new review."""

    body = serializers.CharField(max_length=2000)

    class Meta:
        model = Review
        fields = ["rating", "title", "body"]

    def validate_rating(self, value):
        if not 1 <= value <= 5:
            raise serializers.ValidationError(
                "La valutazione deve essere tra 1 e 5."
            )
        return value
