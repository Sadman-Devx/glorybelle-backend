from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from apps.catalog.models import MediaAsset
from apps.site_content.models import ATELIER_STEP_COUNT, HeroImage, Testimonial
from .media_storage import public_media_url


class ContentMediaAssetSerializer(serializers.ModelSerializer):
    url_400 = serializers.SerializerMethodField()
    url_800 = serializers.SerializerMethodField()
    url_1600 = serializers.SerializerMethodField()

    class Meta:
        model = MediaAsset
        fields = ("id", "url_400", "url_800", "url_1600", "alt_text")
        read_only_fields = fields

    @extend_schema_field(serializers.URLField())
    def get_url_400(self, asset):
        return public_media_url(asset.object_key_400)

    @extend_schema_field(serializers.URLField())
    def get_url_800(self, asset):
        return public_media_url(asset.object_key_800)

    @extend_schema_field(serializers.URLField())
    def get_url_1600(self, asset):
        return public_media_url(asset.object_key_1600)


class AdminHeroImageSerializer(serializers.ModelSerializer):
    media_asset_id = serializers.PrimaryKeyRelatedField(
        source="media_asset",
        queryset=MediaAsset.objects.all(),
    )
    media = ContentMediaAssetSerializer(source="media_asset", read_only=True)

    class Meta:
        model = HeroImage
        fields = (
            "id",
            "media_asset_id",
            "media",
            "sort_order",
            "active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "media", "created_at", "updated_at")


class PublicHeroImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    alt_text = serializers.CharField(source="media_asset.alt_text", read_only=True)

    class Meta:
        model = HeroImage
        fields = ("id", "image_url", "alt_text", "sort_order")
        read_only_fields = fields

    @extend_schema_field(serializers.URLField())
    def get_image_url(self, hero):
        return public_media_url(hero.media_asset.object_key_1600)


class AdminTestimonialSerializer(serializers.ModelSerializer):
    photo_asset_id = serializers.PrimaryKeyRelatedField(
        source="photo_asset",
        queryset=MediaAsset.objects.all(),
    )
    photo = ContentMediaAssetSerializer(source="photo_asset", read_only=True)

    class Meta:
        model = Testimonial
        fields = (
            "id",
            "name",
            "quote",
            "photo_asset_id",
            "photo",
            "active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "photo", "created_at", "updated_at")


class PublicTestimonialSerializer(serializers.ModelSerializer):
    photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Testimonial
        fields = ("id", "name", "quote", "photo_url")
        read_only_fields = fields

    @extend_schema_field(serializers.URLField())
    def get_photo_url(self, testimonial):
        return public_media_url(testimonial.photo_asset.object_key_400)


class AdminInstagramSlotSerializer(serializers.Serializer):
    media_asset_id = serializers.IntegerField()
    media = ContentMediaAssetSerializer()


class AdminInstagramGridSerializer(serializers.Serializer):
    link = serializers.URLField()
    images = serializers.ListField(
        child=AdminInstagramSlotSerializer(allow_null=True),
        min_length=7,
        max_length=7,
    )


class PublicInstagramImageSerializer(serializers.Serializer):
    image_url = serializers.URLField()
    alt_text = serializers.CharField(allow_blank=True)


class PublicInstagramGridSerializer(serializers.Serializer):
    link = serializers.URLField(allow_blank=True)
    images = serializers.ListField(child=PublicInstagramImageSerializer())


class InstagramGridUpdateSerializer(serializers.Serializer):
    link = serializers.URLField(max_length=500)
    image_asset_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1, allow_null=True),
        min_length=7,
        max_length=7,
    )

    def validate_image_asset_ids(self, asset_ids):
        selected_ids = [asset_id for asset_id in asset_ids if asset_id is not None]
        if len(selected_ids) != len(set(selected_ids)):
            raise serializers.ValidationError(
                "Seleziona sette immagini diverse."
            )
        existing_ids = set(
            MediaAsset.objects.filter(pk__in=selected_ids).values_list("pk", flat=True)
        )
        if existing_ids != set(selected_ids):
            raise serializers.ValidationError(
                "Una o più immagini selezionate non esistono."
            )
        return asset_ids


class SiteSettingsSerializer(serializers.Serializer):
    contact_email = serializers.EmailField(allow_blank=True)
    contact_phone = serializers.RegexField(
        r"^[0-9+() .\-]*$",
        max_length=40,
        allow_blank=True,
        error_messages={"invalid": "Usa solo cifre, spazi e i simboli + ( ) . -"},
    )
    contact_hours = serializers.CharField(max_length=120, allow_blank=True)
    whatsapp_number = serializers.RegexField(
        r"^$|^\+(?:[ .()\-]*[0-9]){8,15}[ )]*$",
        max_length=30,
        required=False,
        allow_blank=True,
        error_messages={"invalid": "Scrivi il numero con il prefisso internazionale, es. +39 333 1234567."},
    )
    announcements = serializers.ListField(
        child=serializers.CharField(max_length=120), max_length=5
    )
    legal_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    registered_address = serializers.CharField(max_length=300, required=False, allow_blank=True)
    vat_number = serializers.RegexField(
        r"^[A-Za-z0-9 ]*$",
        max_length=30,
        required=False,
        allow_blank=True,
        error_messages={"invalid": "Usa solo lettere, cifre e spazi."},
    )
    rea_number = serializers.CharField(max_length=60, required=False, allow_blank=True)
    share_capital = serializers.CharField(max_length=60, required=False, allow_blank=True)
    pec = serializers.EmailField(required=False, allow_blank=True)
    return_address = serializers.CharField(max_length=300, required=False, allow_blank=True)


class AboutValueSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=80)
    text = serializers.CharField(max_length=400)


class AboutContentSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, allow_blank=True)
    lead = serializers.CharField(max_length=500, allow_blank=True)
    story = serializers.CharField(max_length=6000, allow_blank=True)
    values = serializers.ListField(child=AboutValueSerializer(), max_length=3)


class _AdminImageFields(serializers.Serializer):
    image_asset_id = serializers.PrimaryKeyRelatedField(
        source="image_asset", queryset=MediaAsset.objects.all(), allow_null=True
    )
    image = ContentMediaAssetSerializer(source="image_asset", read_only=True, allow_null=True)


class AdminAboutSerializer(_AdminImageFields, AboutContentSerializer):
    pass


class _PublicImageFields(serializers.Serializer):
    image_url = serializers.SerializerMethodField()
    image_alt = serializers.SerializerMethodField()

    @extend_schema_field(serializers.CharField(allow_blank=True))
    def get_image_url(self, row):
        asset = row.image_asset
        return public_media_url(asset.object_key_1600) if asset else ""

    @extend_schema_field(serializers.CharField(allow_blank=True))
    def get_image_alt(self, row):
        return row.image_asset.alt_text if row.image_asset else ""


class PublicAboutSerializer(_PublicImageFields, AboutContentSerializer):
    pass


class HomeCraftContentSerializer(serializers.Serializer):
    eyebrow = serializers.CharField(max_length=80, allow_blank=True)
    title = serializers.CharField(max_length=120, allow_blank=True)
    text = serializers.CharField(max_length=600, allow_blank=True)
    button_label = serializers.CharField(max_length=40, allow_blank=True)


class AdminHomeCraftSerializer(_AdminImageFields, HomeCraftContentSerializer):
    pass


class PublicHomeCraftSerializer(_PublicImageFields, HomeCraftContentSerializer):
    pass


class AtelierTypeSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=120, allow_blank=True)
    lead = serializers.CharField(max_length=400, allow_blank=True)
    cta = serializers.CharField(max_length=60, allow_blank=True)
    metals = serializers.CharField(max_length=200, allow_blank=True)
    stones = serializers.CharField(max_length=200, allow_blank=True)
    customisation = serializers.CharField(max_length=200, allow_blank=True)


class AtelierTypesSerializer(serializers.Serializer):
    anelli = AtelierTypeSerializer()
    collane = AtelierTypeSerializer()
    orecchini = AtelierTypeSerializer()


class AtelierStepSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=80, allow_blank=True)
    text = serializers.CharField(max_length=400, allow_blank=True)


class AtelierPageSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, allow_blank=True)
    lead = serializers.CharField(max_length=500, allow_blank=True)
    types = AtelierTypesSerializer()
    steps = serializers.ListField(
        child=AtelierStepSerializer(),
        min_length=ATELIER_STEP_COUNT,
        max_length=ATELIER_STEP_COUNT,
    )


class ShippingPageSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, allow_blank=True)
    lead = serializers.CharField(max_length=500, allow_blank=True)
    shipping_text = serializers.CharField(max_length=4000, allow_blank=True)
    returns_text = serializers.CharField(max_length=2000, allow_blank=True)
    return_steps = serializers.ListField(
        child=serializers.CharField(max_length=300), max_length=6
    )
    custom_text = serializers.CharField(max_length=2000, allow_blank=True)
    warranty_text = serializers.CharField(max_length=2000, allow_blank=True)


class TermsPageSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=30000, allow_blank=True)
    updated_at = serializers.DateTimeField(read_only=True, allow_null=True)
