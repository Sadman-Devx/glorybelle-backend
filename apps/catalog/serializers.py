"""
GLORYBELLE — Catalog Serializers.

Per rule.md: never trust a client-supplied price — the backend resolves
prices from ProductVariant.price_override / Product.base_price.
Per rule.md: use select_related / prefetch_related to avoid N+1 queries.
"""
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from admin_api.media_storage import public_media_url

from .models import Category, Product, ProductImage, ProductVariant


class CategorySerializer(serializers.ModelSerializer):
    """Category with product count."""

    product_count = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "image",
            "parent",
            "is_active",
            "product_count",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.IntegerField())
    def get_product_count(self, obj) -> int:
        # CategoryViewSet annotates `active_product_count` so the list needs one
        # query instead of one COUNT per category. Fall back for other callers
        # (e.g. the nested category inside ProductDetailSerializer).
        annotated = getattr(obj, "active_product_count", None)
        if annotated is not None:
            return annotated
        return obj.products.filter(is_active=True).count()


class ProductImageSerializer(serializers.ModelSerializer):
    """Product image with primary and hover-swap alt."""

    image = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = [
            "id",
            "image",
            "image_alt",
            "alt_text",
            "is_primary",
            "sort_order",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_image(self, obj) -> str | None:
        if obj.media_asset_id:
            return public_media_url(obj.media_asset.object_key_800)
        if not obj.image:
            return None
        image_url = obj.image.url
        request = self.context.get("request")
        return request.build_absolute_uri(image_url) if request else image_url


class ProductVariantSerializer(serializers.ModelSerializer):
    """
    Product variant with resolved price and available stock.

    price = variant override or product base price (server-side resolved)
    available_stock = stock_quantity - reserved_quantity
    """

    price = serializers.SerializerMethodField()
    available_stock = serializers.IntegerField(read_only=True)
    metal_display = serializers.CharField(
        source="get_metal_display", read_only=True
    )

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "metal",
            "metal_display",
            "size",
            "sku",
            "price",
            "available_stock",
            "is_active",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.CharField())
    def get_price(self, obj) -> str:
        return str(obj.price)


class ProductListSerializer(serializers.ModelSerializer):
    """
    Product list serializer — lighter payload for the shop grid.

    Includes: category info, primary image, price range, available metals.

    Performance: every variant/image lookup below goes through the prefetched
    ``obj.variants.all()`` / ``obj.images.all()`` caches. Calling
    ``obj.variants.filter(...)`` would bypass the prefetch and run extra queries
    for every product (N+1), so active variants are filtered in Python.
    """

    category_name = serializers.CharField(source="category.name", read_only=True)
    category_slug = serializers.CharField(source="category.slug", read_only=True)
    metal_display = serializers.CharField(source="get_metal_display", read_only=True)
    gem_display = serializers.CharField(source="get_gem_display", read_only=True)
    primary_image = serializers.SerializerMethodField()
    hover_image = serializers.SerializerMethodField()
    price_range = serializers.SerializerMethodField()
    min_price = serializers.SerializerMethodField()
    available_metals = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "base_price",
            "metal",
            "metal_display",
            "gem",
            "gem_display",
            "purity",
            "is_featured",
            "category_name",
            "category_slug",
            "primary_image",
            "hover_image",
            "price_range",
            "min_price",
            "available_metals",
        ]
        read_only_fields = fields

    @staticmethod
    def _active_variants(obj):
        return [variant for variant in obj.variants.all() if variant.is_active]

    def to_representation(self, obj):
        data = super().to_representation(obj)
        # Listing filtered by metal: label the card with that metal.
        metal = self.context.get("metal")
        if metal:
            data["metal"] = metal
            data["metal_display"] = str(dict(Product.METAL_CHOICES)[metal])
        return data

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_primary_image(self, obj) -> str | None:
        # The grid renders cards ~200-300px wide, so the 400px WebP rendition is
        # enough (the 800px one is only needed on the product detail page).
        img = obj.primary_image
        if img and img.media_asset_id:
            return public_media_url(img.media_asset.object_key_400)
        if img and img.image:
            return self.context["request"].build_absolute_uri(img.image.url)
        return None

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_hover_image(self, obj) -> str | None:
        img = obj.primary_image
        if img and img.image_alt:
            return self.context["request"].build_absolute_uri(img.image_alt.url)
        return None

    def _price_bounds(self, obj):
        variants = self._active_variants(obj)
        metal = self.context.get("metal")
        if metal:
            variants = [variant for variant in variants if variant.metal == metal]
        if not variants:
            return obj.base_price, obj.base_price
        prices = [variant.price for variant in variants]
        return min(prices), max(prices)

    @extend_schema_field(
        serializers.DictField(child=serializers.CharField())
    )
    def get_price_range(self, obj) -> dict[str, str]:
        """Return min/max price across active variants."""
        low, high = self._price_bounds(obj)
        return {"min": str(low), "max": str(high)}

    @extend_schema_field(serializers.CharField())
    def get_min_price(self, obj) -> str:
        """Lowest active-variant price — what the shop card shows."""
        return str(self._price_bounds(obj)[0])

    @extend_schema_field(
        serializers.ListField(child=serializers.CharField())
    )
    def get_available_metals(self, obj) -> list[str]:
        """
        Return list of metals that have REAL availability > 0.

        Available stock = stock_quantity - reserved_quantity (reserved stock
        belongs to active carts). Computed in Python from the prefetched
        variants, so no extra query per product.
        """
        return sorted(
            {
                variant.metal
                for variant in self._active_variants(obj)
                if variant.stock_quantity - variant.reserved_quantity > 0
            }
        )


class ProductDetailSerializer(serializers.ModelSerializer):
    """
    Full product detail — includes all variants, all images, category info.
    """

    category = CategorySerializer(read_only=True)
    variants = ProductVariantSerializer(many=True, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "base_price",
            "metal",
            "gem",
            "purity",
            "is_active",
            "is_featured",
            "category",
            "variants",
            "images",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields