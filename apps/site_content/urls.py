from django.urls import path

from admin_api.content_views import (
    PublicAboutView,
    PublicAtelierView,
    PublicHomeCraftView,
    PublicShippingView,
    PublicHeroListView,
    PublicInstagramGridView,
    PublicSiteSettingsView,
    PublicTermsView,
    PublicTestimonialListView,
)

app_name = "site_content"

urlpatterns = [
    path("settings/", PublicSiteSettingsView.as_view(), name="public-settings"),
    path("about/", PublicAboutView.as_view(), name="public-about"),
    path("home-craft/", PublicHomeCraftView.as_view(), name="public-home-craft"),
    path("atelier/", PublicAtelierView.as_view(), name="public-atelier"),
    path("shipping/", PublicShippingView.as_view(), name="public-shipping"),
    path("terms/", PublicTermsView.as_view(), name="public-terms"),
    path("hero/", PublicHeroListView.as_view(), name="public-hero"),
    path("instagram/", PublicInstagramGridView.as_view(), name="public-instagram"),
    path(
        "testimonials/",
        PublicTestimonialListView.as_view(),
        name="public-testimonials",
    ),
]
