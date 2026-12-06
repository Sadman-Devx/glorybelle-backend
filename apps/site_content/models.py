from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class HeroImage(models.Model):
    media_asset = models.ForeignKey(
        "catalog.MediaAsset",
        on_delete=models.PROTECT,
        related_name="hero_images",
        verbose_name=_("Immagine"),
    )
    sort_order = models.PositiveIntegerField(_("Ordine"), default=0, db_index=True)
    active = models.BooleanField(_("Attiva"), default=True)
    created_at = models.DateTimeField(_("Creata il"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Aggiornata il"), auto_now=True)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = _("Immagine hero")
        verbose_name_plural = _("Immagini hero")

    def __str__(self):
        return f"Hero {self.pk} — {self.media_asset.alt_text or self.media_asset_id}"


class InstagramGrid(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    link = models.URLField(
        _("Link Instagram"),
        max_length=500,
        default="https://www.instagram.com/",
    )
    updated_at = models.DateTimeField(_("Aggiornata il"), auto_now=True)

    class Meta:
        verbose_name = _("Configurazione griglia Instagram")
        verbose_name_plural = _("Configurazione griglia Instagram")
        constraints = [
            models.CheckConstraint(
                condition=Q(pk=1),
                name="sitecontent_instagram_singleton",
            ),
        ]

    def __str__(self):
        return "Griglia Instagram"


class InstagramGridImage(models.Model):
    grid = models.ForeignKey(
        InstagramGrid,
        on_delete=models.CASCADE,
        related_name="images",
    )
    media_asset = models.ForeignKey(
        "catalog.MediaAsset",
        on_delete=models.PROTECT,
        related_name="instagram_images",
        verbose_name=_("Immagine"),
    )
    position = models.PositiveSmallIntegerField(_("Posizione"))

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("Immagine Instagram")
        verbose_name_plural = _("Immagini Instagram")
        constraints = [
            models.UniqueConstraint(
                fields=["grid", "position"],
                name="sitecontent_instagram_position_unique",
            ),
            models.UniqueConstraint(
                fields=["grid", "media_asset"],
                name="sitecontent_instagram_asset_unique",
            ),
            models.CheckConstraint(
                condition=Q(position__lte=6),
                name="sitecontent_instagram_position_lte_6",
            ),
        ]

    def __str__(self):
        return f"Instagram {self.position + 1}"


class Testimonial(models.Model):
    name = models.CharField(_("Nome"), max_length=120)
    quote = models.TextField(_("Recensione"), max_length=2000)
    photo_asset = models.ForeignKey(
        "catalog.MediaAsset",
        on_delete=models.PROTECT,
        related_name="testimonial_photos",
        verbose_name=_("Foto"),
    )
    active = models.BooleanField(_("Attiva"), default=True)
    created_at = models.DateTimeField(_("Creata il"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Aggiornata il"), auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("Testimonianza")
        verbose_name_plural = _("Testimonianze")

    def __str__(self):
        return self.name


class SiteSettings(models.Model):
    """Shop-wide texts. A blank field means "use the storefront default"."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    contact_email = models.EmailField(_("Email di contatto"), blank=True)
    contact_phone = models.CharField(_("Telefono"), max_length=40, blank=True)
    contact_hours = models.CharField(_("Orari"), max_length=120, blank=True)
    whatsapp_number = models.CharField(_("Numero WhatsApp"), max_length=30, blank=True)
    announcements = models.JSONField(_("Barra annunci"), default=list, blank=True)
    # Seller identification shown in the footer, privacy and terms pages. No defaults:
    # only what the owner enters is published.
    legal_name = models.CharField(_("Ragione sociale"), max_length=200, blank=True)
    registered_address = models.CharField(_("Sede legale"), max_length=300, blank=True)
    vat_number = models.CharField(_("Partita IVA"), max_length=30, blank=True)
    rea_number = models.CharField(_("Numero REA"), max_length=60, blank=True)
    share_capital = models.CharField(_("Capitale sociale"), max_length=60, blank=True)
    pec = models.EmailField(_("PEC"), blank=True)
    return_address = models.CharField(_("Indirizzo per i resi"), max_length=300, blank=True)
    updated_at = models.DateTimeField(_("Aggiornata il"), auto_now=True)

    class Meta:
        verbose_name = _("Impostazioni del sito")
        verbose_name_plural = _("Impostazioni del sito")
        constraints = [
            models.CheckConstraint(condition=Q(pk=1), name="sitecontent_settings_singleton"),
        ]

    def __str__(self):
        return "Impostazioni del sito"


class AboutPage(models.Model):
    """Editable "Chi siamo" page. A blank field means "use the storefront default"."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    title = models.CharField(_("Titolo"), max_length=200, blank=True)
    lead = models.TextField(_("Introduzione"), max_length=500, blank=True)
    story = models.TextField(_("Storia"), max_length=6000, blank=True)
    values = models.JSONField(_("Valori"), default=list, blank=True)
    image_asset = models.ForeignKey(
        "catalog.MediaAsset",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="about_pages",
        verbose_name=_("Immagine"),
    )
    updated_at = models.DateTimeField(_("Aggiornata il"), auto_now=True)

    class Meta:
        verbose_name = _("Pagina Chi siamo")
        verbose_name_plural = _("Pagina Chi siamo")
        constraints = [
            models.CheckConstraint(condition=Q(pk=1), name="sitecontent_about_singleton"),
        ]

    def __str__(self):
        return "Chi siamo"


class HomeCraftSection(models.Model):
    """Home page "Tradizione Artigianale" block. Blank = storefront default."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    eyebrow = models.CharField(_("Occhiello"), max_length=80, blank=True)
    title = models.CharField(_("Titolo"), max_length=120, blank=True)
    text = models.TextField(_("Testo"), max_length=600, blank=True)
    button_label = models.CharField(_("Testo del pulsante"), max_length=40, blank=True)
    image_asset = models.ForeignKey(
        "catalog.MediaAsset",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="home_craft_sections",
        verbose_name=_("Immagine"),
    )
    updated_at = models.DateTimeField(_("Aggiornata il"), auto_now=True)

    class Meta:
        verbose_name = _("Sezione Tradizione Artigianale")
        verbose_name_plural = _("Sezione Tradizione Artigianale")
        constraints = [
            models.CheckConstraint(condition=Q(pk=1), name="sitecontent_craft_singleton"),
        ]

    def __str__(self):
        return "Tradizione Artigianale"


# The jewellery types are routes (/atelier/<slug>), so the set is fixed.
ATELIER_SLUGS = ("anelli", "collane", "orecchini")
ATELIER_TYPE_FIELDS = ("title", "lead", "cta", "metals", "stones", "customisation")
ATELIER_STEP_COUNT = 4


def blank_atelier_types():
    return {slug: dict.fromkeys(ATELIER_TYPE_FIELDS, "") for slug in ATELIER_SLUGS}


def blank_atelier_steps():
    return [{"title": "", "text": ""} for _index in range(ATELIER_STEP_COUNT)]


class AtelierPage(models.Model):
    """Editable Atelier texts. A blank field means "use the storefront default"."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    title = models.CharField(_("Titolo"), max_length=200, blank=True)
    lead = models.TextField(_("Introduzione"), max_length=500, blank=True)
    types = models.JSONField(_("Tipologie"), default=blank_atelier_types)
    steps = models.JSONField(_("Come funziona"), default=blank_atelier_steps)
    updated_at = models.DateTimeField(_("Aggiornata il"), auto_now=True)

    class Meta:
        verbose_name = _("Pagina Atelier")
        verbose_name_plural = _("Pagina Atelier")
        constraints = [
            models.CheckConstraint(condition=Q(pk=1), name="sitecontent_atelier_singleton"),
        ]

    def __str__(self):
        return "Atelier"


class ShippingPage(models.Model):
    """Editable "Spedizioni e resi" texts. Blank = storefront default."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    title = models.CharField(_("Titolo"), max_length=200, blank=True)
    lead = models.TextField(_("Introduzione"), max_length=500, blank=True)
    shipping_text = models.TextField(_("Spedizione"), max_length=4000, blank=True)
    returns_text = models.TextField(_("Resi"), max_length=2000, blank=True)
    return_steps = models.JSONField(_("Passaggi del reso"), default=list, blank=True)
    custom_text = models.TextField(_("Gioielli su misura"), max_length=2000, blank=True)
    warranty_text = models.TextField(_("Autenticità e garanzia"), max_length=2000, blank=True)
    updated_at = models.DateTimeField(_("Aggiornata il"), auto_now=True)

    class Meta:
        verbose_name = _("Pagina Spedizioni e resi")
        verbose_name_plural = _("Pagina Spedizioni e resi")
        constraints = [
            models.CheckConstraint(condition=Q(pk=1), name="sitecontent_shipping_singleton"),
        ]

    def __str__(self):
        return "Spedizioni e resi"


class TermsPage(models.Model):
    """Editable "Condizioni di vendita". Blank = storefront default."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    body = models.TextField(_("Testo"), max_length=30000, blank=True)
    updated_at = models.DateTimeField(_("Aggiornata il"), auto_now=True)

    class Meta:
        verbose_name = _("Condizioni di vendita")
        verbose_name_plural = _("Condizioni di vendita")
        constraints = [
            models.CheckConstraint(condition=Q(pk=1), name="sitecontent_terms_singleton"),
        ]

    def __str__(self):
        return "Condizioni di vendita"
