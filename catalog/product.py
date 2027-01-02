"""What the product page shows, the same for the sample catalogue and the database
(docs/DESIGN.md section 8.6). Shop.product_page() fills it in; catalog.views turns it into the
page. Blank values are hidden, and nothing is made up for them."""

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Variant:
    """A ProductVariant: the thing that is sold."""

    sku: str
    label: str  # on its choice button; blank for a product with no options
    price: Decimal
    mrp: Decimal | None  # the struck price: only ever a real prior price, or a sample one
    available: bool  # active, and in stock or made to order
    made_to_order: bool  # track_stock False
    lead_time_days: int | None  # Only from the client's data: always None in the samples.
    width_mm: int | None
    depth_mm: int | None
    height_mm: int | None
    dimensions: list  # [(label, mm)]: the other sizes that apply to this variant
    is_default: bool = False  # the one staff chose to show first
    picture: int | None = None  # the place in the gallery of its first own photo, from 0
    stock: int | None = None  # how many there are. None: no limit (made to order, samples)


def shown_first(variants) -> Variant:
    """The chosen default, or the first other one when it can't be bought now."""
    return min(variants, key=lambda v: (not v.available, not v.is_default))


@dataclass
class LinePage:
    """The part of a ProductPage that a line in the cart or in an order needs."""

    product: object
    pictures: list
    option_label: str


@dataclass
class ProductPage:
    product: object  # name, slug, category and sub (slugs), material and colour (names)
    sku: str
    category_name: str
    sub_name: str
    short_description: str
    description: list  # paragraphs
    finish: str
    key_features: list  # Product.key_features, one per line. Empty: no Key features section.
    care: list
    in_the_box: list
    warranty: str  # Product.warranty: blank until the client gives it.
    origin: str  # Product.country_of_origin, the same
    importer: str  # Product.importer (name and address), for imported goods only
    pictures: list  # file names (samples) or picture dicts: ask Shop.gallery()
    option_label: str  # The selector's legend, such as "Height". Blank: no selector.
    variants: list
    family: list = field(default_factory=list)  # the same item in other colours, this one too
    returns_note: str = ""  # only if this product's returns differ from the shop's
    seo_title: str = ""
    seo_description: str = ""

    @property
    def default(self) -> Variant:
        """The variant shown first, here and on the cards."""
        return shown_first(self.variants)

    def variant(self, sku) -> Variant:
        """The variant with this SKU if it can be bought, otherwise the default. An unknown
        or unavailable ?variant never gives an error."""
        return next((v for v in self.variants if v.sku == sku and v.available), self.default)
