"""The catalogue in the admin: products with their variants, sizes and pictures (S2 milestone 3).

Sizes are typed in centimetres and stored in millimetres. SKUs are typed once. Price changes are
recorded by catalog.price_history, and products are shown, hidden and archived only through
catalog.publishing.
"""

from decimal import Decimal

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db.models import Exists, OuterRef, Q
from django.http import HttpResponseRedirect
from django.utils.html import format_html, format_html_join
from unfold.admin import ModelAdmin, StackedInline, TabularInline
from unfold.decorators import action, display
from unfold.widgets import (
    UnfoldAdminColorInputWidget,
    UnfoldAdminDecimalFieldWidget,
    UnfoldAdminFileFieldWidget,
)

from catalog import product_pictures, publishing
from catalog.models import (
    Category,
    Colour,
    Material,
    Product,
    ProductDimension,
    ProductImage,
    ProductVariant,
)
from core.templatetags.money import inr

# ---------- Sizes in centimetres ----------


class CentimetreField(forms.DecimalField):
    """Typed and shown in centimetres; the value is in millimetres."""

    widget = UnfoldAdminDecimalFieldWidget

    def prepare_value(self, value):
        if isinstance(value, (int, Decimal)):
            return f"{Decimal(value) / 10:f}".removesuffix(".0")
        return value  # What was just typed.

    def to_python(self, value):
        centimetres = super().to_python(value)
        if centimetres is None:
            return None
        if not centimetres.is_finite():
            raise ValidationError("Enter a number.")
        mm = centimetres * 10
        if mm != mm.to_integral_value():
            raise ValidationError("Use at most one decimal place, such as 45.5.")
        if not 0 < mm <= 100_000:
            raise ValidationError("Enter the size in centimetres, more than 0.")
        return mm.to_integral_value()


def centimetre_field(db_field):
    label = str(db_field.verbose_name).replace("(mm)", "(cm)")
    return CentimetreField(
        label=label[:1].upper() + label[1:],
        required=not db_field.blank,
        help_text=db_field.help_text,
    )


class CentimetresMixin:
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name.endswith("_mm"):
            return centimetre_field(db_field)
        return super().formfield_for_dbfield(db_field, request, **kwargs)


# ---------- Categories, materials, colours ----------


class NoBulkDelete:
    """Deleting is one at a time, where the page says what it affects."""

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


@admin.register(Category)
class CategoryAdmin(NoBulkDelete, ModelAdmin):
    list_display = ("__str__", "address", "menu_group", "sort_order", "is_active")
    list_filter = (("parent", admin.RelatedOnlyFieldListFilter), "is_active")
    search_fields = ("name", "parent__name", "path")
    list_select_related = ("parent",)
    ordering = ("path",)
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("address",)
    fieldsets = (
        (None, {"fields": ("parent", "name", "slug", "address", "intro", "is_active")}),
        ("Order and menu", {"fields": ("sort_order", "menu_group", "menu_order")}),
        ("Search engines", {"fields": ("seo_title", "seo_description")}),
    )

    @display(description="Address", ordering="path")
    def address(self, category):
        return f"/shop/{category.path}/" if category.path else "-"

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "parent":
            kwargs["queryset"] = Category.objects.filter(parent=None)
            # The header has room for the five top categories, so staff add sub-categories only.
            kwargs["required"] = True
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        # Other pages link to the five top categories.
        return (*fields, "parent", "slug") if obj and obj.parent_id is None else fields

    def get_prepopulated_fields(self, request, obj=None):
        return {} if obj else self.prepopulated_fields

    def has_delete_permission(self, request, obj=None):
        # The menu, the footer and the home page link to the five top categories.
        if obj is not None and obj.parent_id is None:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(Material)
class MaterialAdmin(NoBulkDelete, ModelAdmin):
    list_display = search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Colour)
class ColourAdmin(NoBulkDelete, ModelAdmin):
    list_display = ("name", "square", "hex")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "hex":
            kwargs["widget"] = UnfoldAdminColorInputWidget
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    @display(description="Square")
    def square(self, colour):
        return format_html(
            '<span style="display:inline-block;width:2rem;height:1.25rem;'
            'border:1px solid currentColor;background:{}"></span>',
            colour.hex,
        )


# ---------- The parts of a product ----------


class PartInline(CentimetresMixin):
    """What the three inlines share."""

    extra = 0

    def _product_id(self, request):
        match = request.resolver_match
        return match.kwargs.get("object_id") if match else None

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "variant":
            kwargs["queryset"] = ProductVariant.objects.filter(
                product_id=self._product_id(request) or 0
            )
            kwargs["empty_label"] = "All variants"
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


def staying(formset):
    """The forms of a formset whose rows will exist after saving."""
    return [
        form
        for form in formset.forms
        if (form.instance.pk or form.has_changed())
        and not (formset.can_delete and formset._should_delete_form(form))
    ]


class VariantForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and "sku" in self.fields:
            self.fields["sku"].disabled = True
            self.fields["sku"].help_text = "It can't be changed."


class VariantFormSet(StackedInline.formset):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        forms_left = staying(self)
        product = self.instance
        if any(f.cleaned_data.get("sku") == product.sku for f in forms_left if product.sku):
            raise ValidationError(
                f"{product.sku} is the product's own SKU. Add something for the variant, such as "
                f"{product.sku}-STD."
            )
        ticked = [f for f in forms_left if f.cleaned_data.get("is_default")]
        newly = [f for f in ticked if "is_default" in f.changed_data]
        if len(newly) > 1:
            raise ValidationError('Tick "Shown first" on one variant only.')
        if not ticked and any("is_default" in f.changed_data for f in forms_left):
            raise ValidationError(
                'One variant must be shown first. Tick "Shown first" on another one instead.'
            )
        if product.is_active and not any(f.cleaned_data.get("is_active") for f in forms_left):
            raise ValidationError(
                "This product is on the website, so one variant must be active. To take the "
                "product off the website, hide it."
            )


class VariantInline(PartInline, StackedInline):
    model = ProductVariant
    form = VariantForm
    formset = VariantFormSet
    can_delete = False  # Its SKU and prices are kept. Untick Active instead.
    collapsible = True
    fields = (
        ("sku", "size_label", "name"),
        ("price", "mrp", "colour"),
        ("track_stock", "stock_qty", "lead_time_days"),
        ("width_mm", "depth_mm", "height_mm"),
        ("is_default", "is_active", "sort_order"),
    )

    def get_extra(self, request, obj=None, **kwargs):
        return 0 if obj else 1

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "price":
            field.label = "Price (₹, GST included)"
            field.help_text = "What the customer pays. Every change is kept in the price history."
        elif db_field.name == "mrp":
            field.label = "MRP (₹, GST included)"
        elif db_field.name == "is_default":
            field.label = "Shown first"
        elif db_field.name == "is_active":
            field.label = "Active"
            field.help_text = "Untick to stop selling this variant."
        elif db_field.name.endswith("_mm"):
            field.help_text = "Only if it differs from the product's."
        return field


class DimensionInline(PartInline, TabularInline):
    model = ProductDimension
    verbose_name = "other size"
    verbose_name_plural = "other sizes, such as Seat height"
    fields = ("label", "value_mm", "variant", "sort_order")


class PhotoWidget(UnfoldAdminFileFieldWidget):
    """Originals are private and have no address, so the field never links to one."""

    def is_initial(self, value):
        return False


class PictureFormSet(TabularInline.formset):
    def clean(self):
        super().clean()
        if any(self.errors) or not self.instance.is_active:
            return
        if not any(form.instance.is_ready for form in staying(self)):
            raise ValidationError(
                "This product is on the website, so one ready picture must stay. Add the new "
                "picture and save, then remove the old one."
            )


class PictureInline(PartInline, TabularInline):
    model = ProductImage
    formset = PictureFormSet
    # Nginx refuses more than 25 MB in one save (client_max_body_size).
    verbose_name_plural = (
        "pictures (the lowest sort order is on the card; add at most 20 MB in one save)"
    )
    readonly_fields = ("preview", "state")
    fields = ("preview", "original", "alt_text", "variant", "sort_order", "state")

    def get_fields(self, request, obj=None):
        fields = super().get_fields(request, obj)
        if self.has_change_permission(request, obj):
            return fields
        # A read-only file field would link to the private original.
        return tuple(name for name in fields if name != "original")

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "original":
            kwargs["widget"] = PhotoWidget(attrs={"accept": "image/jpeg,image/png,image/webp"})
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    @display(description="Picture")
    def preview(self, image):
        return thumbnail(image)

    @display(description="State")
    def state(self, image):
        if not image.pk:
            return "-"
        if image.status == ProductImage.Status.FAILED:
            return image.problem
        if image.status == ProductImage.Status.WAITING:
            return "Being prepared. Open this page again in a minute."
        return f"Ready. {image.warning}".strip()


def thumbnail(image):
    if image is None or not image.is_ready:
        return "-"
    return format_html(
        '<img src="{}" alt="" width="56" height="56" loading="lazy" style="max-width:none">',
        product_pictures.url(image.sizes_key, image.widths[0], "webp"),
    )


# ---------- Filters ----------


class StateFilter(admin.SimpleListFilter):
    """Archived products are left out until somebody asks for them."""

    title = "state"
    parameter_name = "state"

    def lookups(self, request, model_admin):
        return [
            ("shown", "On the website"),
            ("hidden", "Hidden"),
            ("archived", "Archived"),
            ("all", "All, with the archive"),
        ]

    def choices(self, changelist):
        options = super().choices(changelist)
        yield {**next(options), "display": "All, without the archive"}
        yield from options

    def queryset(self, request, queryset):
        return {
            None: queryset.filter(archived_at=None),
            "shown": queryset.filter(is_active=True),
            "hidden": queryset.filter(is_active=False, archived_at=None),
            "archived": queryset.exclude(archived_at=None),
        }.get(self.value(), queryset)


class StockFilter(admin.SimpleListFilter):
    title = "stock"
    parameter_name = "stock"

    def lookups(self, request, model_admin):
        return [("out", "A variant is out of stock"), ("order", "Made to order")]

    def queryset(self, request, queryset):
        variants = ProductVariant.objects.filter(product=OuterRef("pk"), is_active=True)
        if self.value() == "out":
            return queryset.filter(Exists(variants.filter(track_stock=True, stock_qty=0)))
        if self.value() == "order":
            return queryset.filter(Exists(variants.filter(track_stock=False)))
        return queryset


class MissingFilter(admin.SimpleListFilter):
    title = "missing"
    parameter_name = "missing"

    def lookups(self, request, model_admin):
        return [("tax", "Tax code or GST rate"), ("picture", "A ready picture")]

    def queryset(self, request, queryset):
        if self.value() == "tax":
            return queryset.filter(Q(hsn_code="") | Q(code_type="") | Q(gst_rate=None))
        if self.value() == "picture":
            ready = ProductImage.objects.ready().filter(product=OuterRef("pk"))
            return queryset.exclude(Exists(ready))
        return queryset


# ---------- Products ----------


class ProductForm(forms.ModelForm):
    def clean(self):
        cleaned = super().clean()
        if self.instance.is_active:
            for name, text in (
                ("hsn_code", "a tax code"),
                ("code_type", "a tax code type"),
                ("gst_rate", "a GST rate"),
            ):
                if name in cleaned and cleaned[name] in (None, ""):
                    self.add_error(name, f"This product is on the website, so it needs {text}.")
        return cleaned


SAVE_ACTIONS = {
    "save_and_publish": (publishing.publish, "is on the website."),
    "save_and_hide": (publishing.hide, "is hidden."),
    "save_and_archive": (publishing.archive, "is hidden and in the archive."),
    "save_and_restore": (publishing.restore, "is out of the archive, and still hidden."),
}


@admin.register(Product)
class ProductAdmin(CentimetresMixin, ModelAdmin):
    form = ProductForm
    inlines = (VariantInline, PictureInline, DimensionInline)
    list_display = ("photo", "title", "category", "price", "stock", "state", "missing")
    list_display_links = ("photo", "title")
    list_filter = (
        StateFilter,
        StockFilter,
        MissingFilter,
        ("category", admin.RelatedOnlyFieldListFilter),
        ("material", admin.RelatedOnlyFieldListFilter),
        ("colour", admin.RelatedOnlyFieldListFilter),
        "is_featured",
    )
    search_fields = ("name", "sku", "variants__sku", "category__name", "family")
    search_help_text = "Name, SKU, category or the word that links colours."
    ordering = ("name",)
    list_per_page = 50
    actions = ("publish_selected", "hide_selected", "archive_selected", "restore_selected")
    actions_submit_line = tuple(SAVE_ACTIONS)
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("also_in",)
    readonly_fields = ("website_state",)
    fieldsets = (
        ("Website", {"fields": ("website_state", "is_featured")}),
        ("Product", {"fields": ("sku", "name", "slug", "category", "also_in")}),
        (
            "Texts",
            {
                "fields": (
                    "short_description",
                    "description",
                    "key_features",
                    "in_the_box",
                    "care_instructions",
                )
            },
        ),
        (
            "Details",
            {
                "fields": (
                    ("material", "colour", "finish"),
                    ("size_text", "option_label", "family"),
                    ("width_mm", "depth_mm", "height_mm"),
                )
            },
        ),
        (
            "Tax",
            {
                "description": "From the accountant. Needed before the product can be shown.",
                "fields": (("hsn_code", "code_type"), ("gst_rate", "unit")),
            },
        ),
        (
            "Origin, warranty and returns",
            {"fields": ("country_of_origin", "importer", "warranty", "returns_note")},
        ),
        ("Search engines", {"fields": ("seo_title", "seo_description")}),
    )

    # ----- What can be changed -----

    def has_delete_permission(self, request, obj=None):
        return False  # Products are archived, never deleted (PRD CAT-05).

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if obj is None:
            return fields
        # The address may change only while nobody can have a link to it that works.
        return (*fields, "sku", "slug") if obj.is_active else (*fields, "sku")

    def get_prepopulated_fields(self, request, obj=None):
        return {} if obj else self.prepopulated_fields

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "category":
            kwargs["queryset"] = subcategories()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "also_in":
            kwargs["queryset"] = subcategories()
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    # ----- Saving -----

    def save_formset(self, request, form, formset, change):
        """An existing row saves only what was changed on the page: stock sold, or picture sizes
        made, since the page was opened are not undone. Saving a price records it in the price
        history (ProductVariant.save)."""
        formset.save(commit=False)
        for row in formset.deleted_objects:
            row.delete()
        for row, fields in formset.changed_objects:
            row.save(update_fields=[*fields, "updated_at"])
        ordered = {id(f.instance) for f in formset.forms if "sort_order" in f.changed_data}
        for row in formset.new_objects:
            if id(row) not in ordered:
                others = type(row).objects.filter(product=row.product)
                last = others.order_by("-sort_order").values_list("sort_order", flat=True).first()
                row.sort_order = 0 if last is None else last + 1
            row.save()
        formset.save_m2m()

    def save_related(self, request, form, formsets, change):
        """The button's own work comes last, when the variants and pictures are saved."""
        super().save_related(request, form, formsets, change)
        name = getattr(request, "product_action", None)
        if not name:
            return
        act, result = SAVE_ACTIONS[name]
        product = Product.objects.get(pk=form.instance.pk)
        try:
            act(product)
        except ValidationError as error:
            self.message_user(
                request,
                f"Your changes are saved, but {product} is not on the website yet. "
                + " ".join(error.messages),
                messages.ERROR,
            )
        else:
            self.log_change(request, product, result)
            self.message_user(request, f"{product} {result}", messages.SUCCESS)

    def response_change(self, request, obj):
        if getattr(request, "product_action", None):
            return HttpResponseRedirect(request.path)  # Its own message is enough.
        return super().response_change(request, obj)

    def get_actions_submit_line(self, request, object_id):
        """Only the buttons that fit the product's state."""
        product = Product.objects.filter(pk=object_id).first()
        if product is None:
            return []
        if product.is_active:
            fitting = ("save_and_hide", "save_and_archive")
        elif product.archived_at:
            fitting = ("save_and_restore",)
        else:
            fitting = ("save_and_publish", "save_and_archive")
        found = super().get_actions_submit_line(request, object_id)
        return [item for item in found if item.path in fitting]

    @action(description="Save and put on the website", permissions=["change"])
    def save_and_publish(self, request, obj):
        request.product_action = "save_and_publish"

    @action(description="Save and hide", permissions=["change"])
    def save_and_hide(self, request, obj):
        request.product_action = "save_and_hide"

    @action(description="Save and archive", permissions=["change"])
    def save_and_archive(self, request, obj):
        request.product_action = "save_and_archive"

    @action(description="Save and take out of the archive", permissions=["change"])
    def save_and_restore(self, request, obj):
        request.product_action = "save_and_restore"

    # ----- Several at once -----

    def _each(self, request, queryset, act, result):
        done = 0
        for product in Product.objects.filter(pk__in=queryset.values_list("pk", flat=True)):
            try:
                act(product)
                self.log_change(request, product, result)
                done += 1
            except ValidationError as error:
                text = f"{product} was left as it was. {' '.join(error.messages)}"
                self.message_user(request, text, messages.ERROR)
        if done:
            self.message_user(request, f"Done: {done} {result}", messages.SUCCESS)

    @admin.action(description="Put on the website", permissions=["change"])
    def publish_selected(self, request, queryset):
        self._each(request, queryset, publishing.publish, "on the website.")

    @admin.action(description="Hide", permissions=["change"])
    def hide_selected(self, request, queryset):
        self._each(request, queryset, publishing.hide, "hidden.")

    @admin.action(description="Archive (hide and put away)", permissions=["change"])
    def archive_selected(self, request, queryset):
        self._each(request, queryset, publishing.archive, "in the archive.")

    @admin.action(description="Take out of the archive", permissions=["change"])
    def restore_selected(self, request, queryset):
        self._each(request, queryset, publishing.restore, "out of the archive, still hidden.")

    # ----- The list -----

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("category__parent")
            .prefetch_related("variants", "images")
        )

    @display(description="Picture")
    def photo(self, product):
        return thumbnail(next((i for i in product.images.all() if i.is_ready), None))

    @display(description="Product", ordering="name")
    def title(self, product):
        return format_html("{}<br><small>{}</small>", product.name, product.sku)

    @display(description="Price")
    def price(self, product):
        prices = {v.price for v in product.variants.all() if v.is_active}
        if not prices:
            return "-"
        return inr(min(prices)) if len(prices) == 1 else f"From {inr(min(prices))}"

    @display(description="Stock")
    def stock(self, product):
        variants = [v for v in product.variants.all() if v.is_active]
        tracked = [v for v in variants if v.track_stock]
        if not variants:
            return "-"
        if not tracked:
            return "Made to order"
        out = sum(v.stock_qty == 0 for v in tracked)
        total = str(sum(v.stock_qty for v in tracked))
        return f"{total} ({out} out of stock)" if out else total

    @display(
        description="State",
        ordering="is_active",
        label={"On the website": "success", "Hidden": "warning", "Archived": "danger"},
    )
    def state(self, product):
        return state_of(product)

    @display(description="Before it can be shown")
    def missing(self, product):
        if product.is_active:
            return "-"
        found = len(publishing.problems(product))
        if not found:
            return "Ready"
        return f"{found} thing{'s' if found > 1 else ''} to do"

    @display(description="State")
    def website_state(self, product):
        if not product.pk:
            return "Hidden. Save it first, then put it on the website."
        found = publishing.problems(product)
        if product.is_active or not found:
            ready = "" if product.is_active else " It is ready to be shown."
            return f"{state_of(product)}.{ready}"
        items = format_html_join("", "<li>{}</li>", ((text,) for text in found))
        return format_html(
            '{}. Before it can be shown:<ul style="list-style:disc;padding-left:1.25rem">{}</ul>',
            state_of(product),
            items,
        )


def state_of(product) -> str:
    if product.archived_at:
        return "Archived"
    return "On the website" if product.is_active else "Hidden"


def subcategories():
    return Category.objects.exclude(parent=None).select_related("parent").order_by("path")
