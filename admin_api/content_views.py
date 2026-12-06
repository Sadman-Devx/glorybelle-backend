from django.db import transaction
from django.db.models import Max
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import filters, generics
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.site_content.models import (
    AboutPage,
    AtelierPage,
    HeroImage,
    HomeCraftSection,
    InstagramGrid,
    InstagramGridImage,
    ShippingPage,
    SiteSettings,
    TermsPage,
    Testimonial,
)

from .authentication import AdminJWTAuthentication
from .content_serializers import (
    AdminAboutSerializer,
    AdminHeroImageSerializer,
    AdminHomeCraftSerializer,
    AdminInstagramGridSerializer,
    AdminTestimonialSerializer,
    AtelierPageSerializer,
    ContentMediaAssetSerializer,
    InstagramGridUpdateSerializer,
    PublicAboutSerializer,
    PublicHeroImageSerializer,
    PublicHomeCraftSerializer,
    PublicInstagramGridSerializer,
    PublicTestimonialSerializer,
    ShippingPageSerializer,
    SiteSettingsSerializer,
    TermsPageSerializer,
)
from .media_storage import public_media_url
from .pagination import AdminPagination
from .permissions import IsAdminReaderManagerWriter


class AdminHeroListCreateView(generics.ListCreateAPIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [IsAdminReaderManagerWriter]
    serializer_class = AdminHeroImageSerializer
    pagination_class = AdminPagination
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["active"]
    search_fields = ["media_asset__alt_text"]
    ordering_fields = ["sort_order", "created_at", "active"]
    ordering = ["sort_order", "pk"]

    def get_queryset(self):
        return HeroImage.objects.select_related("media_asset").all()

    def perform_create(self, serializer):
        if "sort_order" in self.request.data:
            serializer.save()
            return
        last_order = HeroImage.objects.aggregate(value=Max("sort_order"))["value"]
        serializer.save(sort_order=0 if last_order is None else last_order + 1)


class AdminHeroDetailView(generics.RetrieveUpdateDestroyAPIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [IsAdminReaderManagerWriter]
    serializer_class = AdminHeroImageSerializer

    def get_queryset(self):
        return HeroImage.objects.select_related("media_asset")


class AdminInstagramGridView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [IsAdminReaderManagerWriter]

    @extend_schema(responses=AdminInstagramGridSerializer)
    def get(self, request):
        grid = InstagramGrid.objects.filter(pk=1).first()
        slots = [None] * 7
        if grid:
            for image in grid.images.select_related("media_asset"):
                slots[image.position] = {
                    "media_asset_id": image.media_asset_id,
                    "media": ContentMediaAssetSerializer(image.media_asset).data,
                }
        return Response(
            {
                "link": grid.link if grid else "https://www.instagram.com/",
                "images": slots,
            }
        )

    @extend_schema(
        request=InstagramGridUpdateSerializer,
        responses=AdminInstagramGridSerializer,
    )
    def put(self, request):
        serializer = InstagramGridUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        with transaction.atomic():
            grid, _ = InstagramGrid.objects.get_or_create(pk=1)
            grid.link = values["link"]
            grid.save(update_fields=["link", "updated_at"])
            grid.images.all().delete()
            InstagramGridImage.objects.bulk_create(
                [
                    InstagramGridImage(
                        grid=grid,
                        media_asset_id=asset_id,
                        position=position,
                    )
                    for position, asset_id in enumerate(values["image_asset_ids"])
                    if asset_id is not None
                ]
            )
        return self.get(request)


class AdminTestimonialListCreateView(generics.ListCreateAPIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [IsAdminReaderManagerWriter]
    serializer_class = AdminTestimonialSerializer
    pagination_class = AdminPagination
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["active"]
    search_fields = ["name", "quote"]
    ordering_fields = ["name", "created_at", "active"]
    ordering = ["-created_at", "-pk"]

    def get_queryset(self):
        return Testimonial.objects.select_related("photo_asset").all()


class AdminTestimonialDetailView(generics.RetrieveUpdateDestroyAPIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [IsAdminReaderManagerWriter]
    serializer_class = AdminTestimonialSerializer

    def get_queryset(self):
        return Testimonial.objects.select_related("photo_asset")


class PublicHeroListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = PublicHeroImageSerializer
    pagination_class = AdminPagination
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["media_asset__alt_text"]
    ordering_fields = ["sort_order"]
    ordering = ["sort_order", "pk"]

    def get_queryset(self):
        return HeroImage.objects.filter(active=True).select_related("media_asset")


class PublicInstagramGridView(APIView):
    permission_classes = [AllowAny]
    http_method_names = ["get", "head", "options"]

    @extend_schema(responses=PublicInstagramGridSerializer)
    def get(self, request):
        grid = InstagramGrid.objects.filter(pk=1).first()
        if not grid:
            return Response({"link": "", "images": []})
        images = list(
            grid.images.select_related("media_asset").order_by("position", "pk")
        )
        if len(images) != 7 or [image.position for image in images] != list(range(7)):
            return Response({"link": "", "images": []})
        return Response(
            {
                "link": grid.link,
                "images": [
                    {
                        "image_url": public_media_url(image.media_asset.object_key_800),
                        "alt_text": image.media_asset.alt_text,
                    }
                    for image in images
                ],
            }
        )


class PublicTestimonialListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = PublicTestimonialSerializer
    pagination_class = AdminPagination
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "quote"]
    ordering_fields = ["name", "created_at"]
    ordering = ["-created_at", "-pk"]

    def get_queryset(self):
        return Testimonial.objects.filter(active=True).select_related("photo_asset")


def _singleton(model):
    """The saved row, or an unsaved one holding the (blank) defaults. GET never writes."""
    return model.objects.filter(pk=1).first() or model(pk=1)


class _AdminSingletonView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [IsAdminReaderManagerWriter]
    model = None
    serializer_class = None

    def get(self, request):
        return Response(self.serializer_class(_singleton(self.model)).data)

    def put(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            row, _ = self.model.objects.update_or_create(
                pk=1, defaults=serializer.validated_data
            )
        return Response(self.serializer_class(row).data)


@extend_schema(request=SiteSettingsSerializer, responses=SiteSettingsSerializer)
class AdminSiteSettingsView(_AdminSingletonView):
    model = SiteSettings
    serializer_class = SiteSettingsSerializer


@extend_schema(request=AdminAboutSerializer, responses=AdminAboutSerializer)
class AdminAboutView(_AdminSingletonView):
    model = AboutPage
    serializer_class = AdminAboutSerializer


@extend_schema(request=AdminHomeCraftSerializer, responses=AdminHomeCraftSerializer)
class AdminHomeCraftView(_AdminSingletonView):
    model = HomeCraftSection
    serializer_class = AdminHomeCraftSerializer


@extend_schema(request=AtelierPageSerializer, responses=AtelierPageSerializer)
class AdminAtelierView(_AdminSingletonView):
    model = AtelierPage
    serializer_class = AtelierPageSerializer


@extend_schema(request=ShippingPageSerializer, responses=ShippingPageSerializer)
class AdminShippingView(_AdminSingletonView):
    model = ShippingPage
    serializer_class = ShippingPageSerializer


@extend_schema(request=TermsPageSerializer, responses=TermsPageSerializer)
class AdminTermsView(_AdminSingletonView):
    model = TermsPage
    serializer_class = TermsPageSerializer


class _PublicSingletonView(APIView):
    permission_classes = [AllowAny]
    http_method_names = ["get", "head", "options"]
    model = None
    serializer_class = None

    def get(self, request):
        return Response(self.serializer_class(_singleton(self.model)).data)


@extend_schema(responses=SiteSettingsSerializer)
class PublicSiteSettingsView(_PublicSingletonView):
    model = SiteSettings
    serializer_class = SiteSettingsSerializer


@extend_schema(responses=PublicAboutSerializer)
class PublicAboutView(_PublicSingletonView):
    model = AboutPage
    serializer_class = PublicAboutSerializer


@extend_schema(responses=PublicHomeCraftSerializer)
class PublicHomeCraftView(_PublicSingletonView):
    model = HomeCraftSection
    serializer_class = PublicHomeCraftSerializer


@extend_schema(responses=AtelierPageSerializer)
class PublicAtelierView(_PublicSingletonView):
    model = AtelierPage
    serializer_class = AtelierPageSerializer


@extend_schema(responses=ShippingPageSerializer)
class PublicShippingView(_PublicSingletonView):
    model = ShippingPage
    serializer_class = ShippingPageSerializer


@extend_schema(responses=TermsPageSerializer)
class PublicTermsView(_PublicSingletonView):
    model = TermsPage
    serializer_class = TermsPageSerializer
