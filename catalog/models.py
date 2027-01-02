"""The store's catalogue (docs/DATA_MODEL.md section 4, docs/S2_PLAN.md).

The listings and the menu read these while CATALOGUE_SOURCE is "database" (catalog.database). The
cart, checkout and home page show catalog.sample until S2 milestone 7.

Rules that hold however a row is saved, because they are in save():
- a SKU is registered once, never changes and is never used again (SkuRegistry);
- a product with variants has exactly one default variant;
- every change of price or visibility is in PriceHistory (catalog.price_history).
"""

import hashlib
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.core.validators import MinValueValidator, RegexValidator
from django.db import IntegrityError, models, transaction
from django.db.models import F, Q
from django.db.models.signals import post_delete
from django.dispatch import receiver

from catalog import price_history, product_pictures
from catalog.skus import MAX_LENGTH, sku_error
from core import pictures
from core.models import TimeStampedModel
from core.tax import CodeType, code_error, gst_rate_error
from core.units import DEFAULT_UNIT, SHOP_UNITS, Unit


def plain(problem: str) -> str:
    """A message from core.tax for staff, without its field names."""
    text = problem.replace("'hsn_code'", "the tax code").replace("'gst_rate'", "the GST rate")
    return f"{text[:1].upper()}{text[1:]}."


class GuardedQuerySet(models.QuerySet):
    """Refuses the shortcuts that would skip save() and its rules."""

    guarded: tuple[str, ...] = ()

    def update(self, **values):
        found = sorted(set(values) & set(self.guarded))
        if found:
            raise TypeError(f"update() would skip the rules for {', '.join(found)}. Use save().")
        return super().update(**values)

    update.alters_data = True

    def bulk_create(self, *args, **kwargs):
        raise TypeError("bulk_create() would skip the catalogue's rules. Save one at a time.")


class PermanentQuerySet(models.QuerySet):
    """For records that are never edited or deleted."""

    def _refuse(self, *args, **kwargs):
        raise TypeError(f"{self.model._meta.verbose_name_plural.capitalize()} are permanent.")

    update = delete = bulk_update = bulk_create = _refuse


class Category(TimeStampedModel):
    """A top category (Steel) or a sub-category in it (Lockers). Two levels at most."""

    # /shop/search/ is the search page.
    RESERVED_SLUGS = ("search",)

    parent = models.ForeignKey(
        "self", models.PROTECT, null=True, blank=True, related_name="children"
    )
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, db_index=False)
    path = models.CharField(
        max_length=201,
        unique=True,
        editable=False,
        help_text='The address after /shop/, such as "steel" or "steel/bunk-beds".',
    )
    intro = models.TextField(blank=True)
    menu_group = models.CharField(
        max_length=60,
        blank=True,
        help_text='For a sub-category: its heading in the menu, such as "Storage".',
    )
    menu_order = models.IntegerField(default=0)
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    seo_title = models.CharField("SEO title", max_length=70, blank=True)
    seo_description = models.CharField("SEO description", max_length=160, blank=True)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["sort_order", "name"]

    def __str__(self):
        return f"{self.parent.name} > {self.name}" if self.parent_id else self.name

    def clean(self):
        if self.slug.lower() in self.RESERVED_SLUGS:
            raise ValidationError({"slug": f'"{self.slug}" is kept for a page of the shop.'})
        if self.parent_id:
            if self.parent.parent_id or self.parent_id == self.pk:
                raise ValidationError({"parent": "Choose a top category: there are two levels."})
            if self.pk and self.children.exists():
                raise ValidationError({"parent": "This category has sub-categories of its own."})
        path = self._path()
        if Category.objects.filter(path=path).exclude(pk=self.pk).exists():
            raise ValidationError({"slug": f"/shop/{path}/ is already another category."})

    def _path(self):
        return f"{self.parent.slug}/{self.slug}" if self.parent_id else self.slug

    def save(self, *args, **kwargs):
        self.clean()
        self.path = self._path()
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = {*kwargs["update_fields"], "path"}
        with transaction.atomic():
            super().save(*args, **kwargs)
            for child in self.children.all():
                child.parent = self
                if child.path != child._path():
                    child.save()


class Material(TimeStampedModel):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Colour(TimeStampedModel):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)
    hex = models.CharField(
        max_length=7,
        validators=[RegexValidator(r"^#[0-9A-Fa-f]{6}\Z", "Use six digits, such as #26364F.")],
        help_text="The colour of its square on the product page, such as #26364F.",
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class SkuRegistry(TimeStampedModel):
    """Every code ever used for a product or variant, so that none is used twice. A code stays
    here when its product is gone."""

    class Kind(models.TextChoices):
        PRODUCT = "product", "Product"
        VARIANT = "variant", "Variant"
        RESERVED = "reserved", "Reserved"

    code = models.CharField(max_length=MAX_LENGTH, unique=True)
    kind = models.CharField(max_length=10, choices=Kind)

    objects = PermanentQuerySet.as_manager()

    class Meta:
        verbose_name = "SKU"
        ordering = ["code"]

    def __str__(self):
        return self.code

    @classmethod
    def problem(cls, code) -> str | None:
        """Why a new product or variant can't have this SKU, or None."""
        from catalog.sample import sample_skus

        error = sku_error(code)
        if not error and code in sample_skus():
            error = f"{code} is the code of a sample product on the preview website. Use another."
        if not error and cls.objects.filter(code=code).exists():
            error = f"{code} is already used, or was used before. A SKU is never used again."
        return error

    @classmethod
    def claim(cls, code, kind):
        """Register a new SKU, in the transaction that saves its product or variant."""
        error = cls.problem(code)
        if not error:
            try:
                with transaction.atomic():
                    return cls.objects.create(code=code, kind=kind)
            except IntegrityError:  # another transaction registered it a moment ago
                error = f"{code} is already used."
        raise ValidationError({"sku": error})

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise TypeError("SKUs are permanent.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("SKUs are permanent.")


class SkuModel(TimeStampedModel):
    """A product or variant: its SKU is registered when it is created, and then never changes."""

    sku_kind: str

    sku = models.CharField(
        "SKU",
        max_length=MAX_LENGTH,
        unique=True,
        help_text="Capital letters, digits and hyphens. It can't be changed later.",
    )

    class Meta:
        abstract = True

    def _stored(self, *fields):
        """The saved values of these fields, as a dict."""
        return type(self)._base_manager.filter(pk=self.pk).values(*fields).first() or {}

    def _check_sku(self):
        if self._state.adding:
            error = SkuRegistry.problem(self.sku)
        else:
            old = self._stored("sku").get("sku")
            error = None if old == self.sku else f"The SKU can't be changed. It is {old}."
        if error:
            raise ValidationError({"sku": error})

    def clean(self):
        super().clean()
        self._check_sku()


class ProductQuerySet(GuardedQuerySet):
    guarded = ("sku", "is_active", "archived_at")

    def in_shop(self):
        """On the website, and sold by number or set: the rest are for the 3D planner only."""
        return self.filter(is_active=True, unit__in=SHOP_UNITS)


class Product(SkuModel):
    """A design, such as one sofa. What is sold is its variants. Hidden until is_active."""

    sku_kind = SkuRegistry.Kind.PRODUCT

    category = models.ForeignKey(
        Category,
        models.PROTECT,
        related_name="products",
        help_text="Its main sub-category. The product page's breadcrumb uses it.",
    )
    also_in = models.ManyToManyField(
        Category,
        blank=True,
        related_name="also_products",
        help_text="Other sub-categories that list it too, such as Fabric sofas.",
    )
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    short_description = models.CharField(max_length=250, blank=True)
    description = models.TextField(blank=True)
    key_features = models.TextField(blank=True, help_text="One on each line.")
    in_the_box = models.TextField(blank=True, help_text="One on each line.")
    care_instructions = models.TextField(blank=True, help_text="One on each line.")

    material = models.ForeignKey(Material, models.PROTECT, null=True, blank=True)
    colour = models.ForeignKey(Colour, models.PROTECT, null=True, blank=True)
    finish = models.CharField(max_length=100, blank=True)
    family = models.SlugField(
        max_length=100,
        blank=True,
        help_text="The same word for products that are one item in other colours.",
    )
    size_text = models.CharField(
        "size on the card", max_length=50, blank=True, help_text='Such as "3 seater".'
    )
    width_mm = models.PositiveIntegerField("width (mm)", null=True, blank=True)
    depth_mm = models.PositiveIntegerField("depth (mm)", null=True, blank=True)
    height_mm = models.PositiveIntegerField("height (mm)", null=True, blank=True)
    option_label = models.CharField(
        max_length=50,
        blank=True,
        help_text='What the customer chooses between, such as "Height". Blank: no choice.',
    )

    hsn_code = models.CharField("HSN or SAC code", max_length=8, blank=True)
    code_type = models.CharField(max_length=3, choices=CodeType, blank=True)
    gst_rate = models.DecimalField(
        "GST rate (%)",
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Such as 18. Blank means not known yet, never 0%.",
    )
    unit = models.CharField(
        max_length=5,
        choices=Unit,
        default=DEFAULT_UNIT,
        help_text="Products sold by running or square feet are for the 3D planner only.",
    )

    country_of_origin = models.CharField(max_length=100, blank=True)
    importer = models.TextField(
        blank=True, help_text="The importer's name and address, for imported goods only."
    )
    warranty = models.TextField(blank=True)
    returns_note = models.TextField(
        blank=True, help_text="Only if this product's returns differ from the shop's."
    )

    # Changed only by catalog.publishing, which checks the product first.
    is_active = models.BooleanField("on the website", default=False)
    archived_at = models.DateTimeField(null=True, blank=True, editable=False)
    is_featured = models.BooleanField(default=False)
    seo_title = models.CharField("SEO title", max_length=70, blank=True)
    seo_description = models.CharField("SEO description", max_length=160, blank=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["category", "is_active"]),
            models.Index(fields=["is_featured", "is_active"]),
            models.Index(fields=["family"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(is_active=False) | Q(archived_at=None),
                name="catalog_product_archived_is_hidden",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.sku})"

    def clean(self):
        super().clean()
        errors = {}
        if self.category_id and not self.category.parent_id:
            errors["category"] = "Choose a sub-category, such as Lockers, not a top category."
        if bool(self.hsn_code) != bool(self.code_type):
            errors["hsn_code"] = "Fill in the code and its type together, or leave both blank."
        elif self.hsn_code and (problem := code_error(self.hsn_code, self.code_type)):
            errors["hsn_code"] = plain(problem)
        if self.gst_rate is not None and (problem := gst_rate_error(self.gst_rate)):
            errors["gst_rate"] = plain(problem)
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        fields = kwargs.get("update_fields")
        adding = self._state.adding
        with transaction.atomic():
            if adding:
                SkuRegistry.claim(self.sku, self.sku_kind)
            elif fields is None or "sku" in fields:
                self._check_sku()
            super().save(*args, **kwargs)
            if not adding and (fields is None or "is_active" in fields):
                price_history.sync(self.pk)


class ProductVariantQuerySet(GuardedQuerySet):
    guarded = ("sku", "price", "is_active", "is_default", "product", "product_id")

    def by_sku(self, skus) -> dict[str, "ProductVariant"]:
        """Variants by SKU, with their product, in one query. SKUs must match exactly: MySQL
        ignores capitals, so the result is checked again here. Unknown SKUs are left out."""
        wanted = set(skus)
        found = self.select_related("product").filter(sku__in=wanted) if wanted else []
        return {variant.sku: variant for variant in found if variant.sku in wanted}


class ProductVariant(SkuModel):
    """What is sold: one size or version of a product, with its own price and stock."""

    sku_kind = SkuRegistry.Kind.VARIANT

    product = models.ForeignKey(Product, models.PROTECT, related_name="variants")
    name = models.CharField(max_length=100, blank=True, help_text='Such as "Grey, 3 seater".')
    colour = models.ForeignKey(Colour, models.PROTECT, null=True, blank=True)
    size_label = models.CharField(
        max_length=50, blank=True, help_text='On its choice button, such as "183 cm".'
    )
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="What the customer pays, GST included.",
    )
    mrp = models.DecimalField(
        "MRP",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="For your records. It is never shown struck through or used for a discount.",
    )
    track_stock = models.BooleanField(
        default=True, help_text="Untick for made to order: it can be bought with no stock."
    )
    stock_qty = models.PositiveIntegerField("stock", default=0)
    lead_time_days = models.PositiveSmallIntegerField(
        "days to make",
        null=True,
        blank=True,
        help_text="Only the real number of days. Blank: we confirm the date after the order.",
    )
    width_mm = models.PositiveIntegerField("width (mm)", null=True, blank=True)
    depth_mm = models.PositiveIntegerField("depth (mm)", null=True, blank=True)
    height_mm = models.PositiveIntegerField("height (mm)", null=True, blank=True)
    is_default = models.BooleanField(
        default=False, help_text="The one shown first. Choosing it here unticks the others."
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.IntegerField(default=0)

    objects = ProductVariantQuerySet.as_manager()

    class Meta:
        ordering = ["sort_order", "pk"]
        indexes = [
            models.Index(fields=["product", "is_active"]),
            models.Index(fields=["price"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0), name="catalog_variant_price_above_0"),
            models.CheckConstraint(
                condition=Q(mrp=None) | Q(mrp__gte=F("price")),
                name="catalog_variant_mrp_not_below_price",
                violation_error_message="The MRP can't be lower than the price.",
            ),
        ]

    def __str__(self):
        return self.sku

    @property
    def is_available(self) -> bool:
        """Whether it can be bought: on the website, and in stock or made to order."""
        on_sale = self.is_active and self.product.is_active
        return on_sale and (not self.track_stock or self.stock_qty > 0)

    def _check_product(self):
        if not self._state.adding and self._stored("product_id").get("product_id") != (
            self.product_id
        ):
            raise ValidationError({"product": "A variant can't move to another product."})

    def clean(self):
        super().clean()
        self._check_product()

    def _check_price(self):
        """A price typed in code gets the same checks as one typed in a form."""
        if isinstance(self.price, float):
            raise ValidationError({"price": "Use a Decimal or a whole number, never a float."})
        try:
            self.price = self._meta.get_field("price").clean(self.price, self)
        except ValidationError as error:
            raise ValidationError({"price": error.messages}) from None

    def save(self, *args, **kwargs):
        fields = kwargs.get("update_fields")
        adding = self._state.adding

        def saving(*names):
            return fields is None or not set(names).isdisjoint(fields)

        with transaction.atomic():
            # Changes to one product's variants wait for each other here.
            Product.objects.select_for_update().get(pk=self.product_id)
            if adding:
                SkuRegistry.claim(self.sku, self.sku_kind)
            elif saving("sku"):
                self._check_sku()
            if saving("product", "product_id"):
                self._check_product()
            if saving("price"):
                self._check_price()
            if saving("is_default"):
                others = ProductVariant._base_manager.filter(product_id=self.product_id)
                others = others.exclude(pk=self.pk).filter(is_default=True)
                if self.is_default:
                    others.update(is_default=False)
                elif not others.exists():
                    self.is_default = True
            super().save(*args, **kwargs)
            if saving("price", "is_active"):
                price_history.sync(self.product_id)


class ProductDimension(TimeStampedModel):
    """Another size in the product page's table, such as Seat height."""

    product = models.ForeignKey(Product, models.CASCADE, related_name="dimensions")
    variant = models.ForeignKey(
        ProductVariant,
        models.CASCADE,
        null=True,
        blank=True,
        related_name="dimensions",
        help_text="Blank: the same for every variant.",
    )
    label = models.CharField(max_length=60)
    value_mm = models.PositiveIntegerField("size (mm)", validators=[MinValueValidator(1)])
    sort_order = models.IntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]

    def __str__(self):
        return self.label

    def clean(self):
        _check_variant(self)


def original_storage():
    return storages["private"]


class ProductImageQuerySet(models.QuerySet):
    def ready(self):
        """Photos that pages can show. Only these count for publishing a product."""
        return self.exclude(sizes_key="")


class ProductImage(TimeStampedModel):
    """A product photo. The first one is on the card.

    save() checks a new original, and starts making the sizes that pages show once the row is
    saved (catalog.product_pictures). When a photo is replaced, its old sizes stay on the website
    until the new ones are ready.
    """

    class Status(models.TextChoices):
        WAITING = "waiting", "Being prepared"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    product = models.ForeignKey(Product, models.CASCADE, related_name="images")
    variant = models.ForeignKey(
        ProductVariant, models.CASCADE, null=True, blank=True, related_name="images"
    )
    # Not an ImageField: its own check would answer first, with less helpful messages.
    original = models.FileField(
        "photo",
        storage=original_storage,
        upload_to="products/originals/",
        help_text="JPG, PNG or WebP, square, at least 1200 x 1200 pixels (2000 x 2000 or more is "
        "best), up to 15 MB.",
    )
    alt_text = models.CharField(
        max_length=200, blank=True, help_text="What the photo shows. Blank: the product's name."
    )
    sort_order = models.IntegerField(default=0)

    # Filled in by the store, never by hand.
    width = models.PositiveIntegerField(default=0, editable=False)
    height = models.PositiveIntegerField(default=0, editable=False)
    sha256 = models.CharField(max_length=64, blank=True, editable=False)
    status = models.CharField(max_length=10, choices=Status, default=Status.WAITING, editable=False)
    problem = models.CharField(max_length=200, blank=True, editable=False)
    sizes_key = models.CharField(max_length=40, blank=True, editable=False)
    widths = models.JSONField(default=list, blank=True, editable=False)

    objects = ProductImageQuerySet.as_manager()

    class Meta:
        ordering = ["sort_order", "pk"]

    def __str__(self):
        return self.alt_text or self.original.name

    @property
    def is_ready(self) -> bool:
        return bool(self.sizes_key)

    @property
    def warning(self) -> str:
        """For staff: what could be better about this photo, or ""."""
        return pictures.small_warning(min(self.width, self.height)) if self.width else ""

    def picture(self, alt="") -> dict | None:
        """What templates show: components/image.html's keys, with preview (the JPG for links) and
        zoom (the largest file) as well. Only the zoom has the 2000 px one. None until the sizes
        are ready."""
        if not self.is_ready:
            return None

        shown = [w for w in self.widths if w < product_pictures.ZOOM_WIDTH]

        def srcset(kind):
            return ", ".join(f"{product_pictures.url(self.sizes_key, w, kind)} {w}w" for w in shown)

        width, largest = shown[-1], self.widths[-1]
        return {
            "url": product_pictures.url(self.sizes_key, width, "webp"),
            "srcset": srcset("webp"),
            "avif": srcset("avif"),
            "preview": product_pictures.url(self.sizes_key, product_pictures.PREVIEW_WIDTH, "jpg"),
            "zoom": {
                "url": product_pictures.url(self.sizes_key, largest, "webp"),
                "width": largest,
                "height": largest,
            },
            "width": width,
            "height": width,
            "alt": self.alt_text or alt,
        }

    def _check_original(self) -> bool:
        """Check a newly chosen file, once. True if there is one."""
        file = self.original
        if not file or file._committed:
            return False
        if getattr(self, "_checked_file", None) is not file.file:
            file.seek(0)
            # Never more than the limit in memory, whatever was sent.
            data = file.read(pictures.MAX_BYTES + 1)
            if len(data) <= pictures.MAX_BYTES:
                checked, _picture = pictures.read(data)
            else:
                pictures.refuse_size(file.size)
            file.seek(0)
            self.width, self.height = checked.width, checked.height
            self.sha256 = hashlib.sha256(data).hexdigest()
            self._checked_file = file.file
        return True

    def clean(self):
        _check_variant(self)
        try:
            self._check_original()
        except ValidationError as error:
            raise ValidationError({"original": error.messages}) from None

    def save(self, *args, **kwargs):
        fields = kwargs.get("update_fields")
        new = (fields is None or "original" in fields) and self._check_original()
        if not new:
            super().save(*args, **kwargs)
            return
        if fields is not None:
            kwargs["update_fields"] = {*fields, "width", "height", "sha256", "status", "problem"}
        self.status, self.problem = self.Status.WAITING, ""
        with transaction.atomic():
            old = type(self).objects.filter(pk=self.pk).values_list("original", flat=True).first()
            super().save(*args, **kwargs)
            pk, name = self.pk, self.original.name
            transaction.on_commit(lambda: product_pictures.start(pk), robust=True)
            if old and old != name:
                transaction.on_commit(lambda: _delete_original(old), robust=True)


def _delete_original(name):
    ProductImage._meta.get_field("original").storage.delete(name)


@receiver(post_delete, sender=ProductImage)
def delete_picture_files(instance, **kwargs):
    """Also when the product is deleted, which skips ProductImage.delete()."""
    key, widths, name = instance.sizes_key, instance.widths, instance.original.name
    transaction.on_commit(lambda: product_pictures.delete_files(key, widths), robust=True)
    if name:
        transaction.on_commit(lambda: _delete_original(name), robust=True)


def _check_variant(row):
    if row.variant_id and row.variant.product_id != row.product_id:
        raise ValidationError({"variant": "Choose a variant of the same product."})


class PriceHistory(TimeStampedModel):
    """One period in which a customer could have paid this price. Written only by
    catalog.price_history, and never edited or deleted, apart from closing the open row."""

    variant = models.ForeignKey(ProductVariant, models.PROTECT, related_name="price_history")
    price = models.DecimalField(max_digits=12, decimal_places=2)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True, help_text="Blank: the price now.")

    objects = PermanentQuerySet.as_manager()

    class Meta:
        verbose_name = "price history row"
        ordering = ["variant", "starts_at", "pk"]
        indexes = [models.Index(fields=["variant", "starts_at"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at=None) | Q(ends_at__gte=F("starts_at")),
                name="catalog_price_history_ends_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.variant} {self.price}"

    def close(self, at):
        if self.ends_at is not None:
            raise TypeError("This period is already closed.")
        self.ends_at = at
        super().save(update_fields=["ends_at", "updated_at"])

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise TypeError("Price history rows are permanent.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("Price history rows are permanent.")
