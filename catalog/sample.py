"""SAMPLE SHOP DATA for the listing pages (/shop/, /shop/<category>/, /shop/<category>/<sub>/).
Phase S2 replaces it.

Invented products for layout only: names, prices and pictures are placeholders, never real
stock of the business. No ratings, reviews, bestseller tags or delivery promises. About half
the products get a sample MRP (a 5-40% discount), but only while SHOW_SAMPLE_CONTENT is True,
as with the sample reviews: a real MRP must be a price really charged before (DATA_MODEL.md).
The first 47 products use the sample pictures in static/images/sample/ (two each, the second
shown on hover); set 2 uses static/images/sample/products/ (one each).

The categories and sub-categories are the mega menu's (core.nav_sample), so every menu link
has products behind it, or the empty state.

list_products() does the filtering, sorting and paging in Python on SAMPLE_PRODUCTS. In S2
it takes a queryset of active variants instead (Product, ProductVariant, Material, Colour,
DATA_MODEL.md section 4) and returns the same shape, so the views and templates stay.

Three filter groups: Price (a slider over PRICE_LADDER steps), Product type (the category's
sub-categories, or the categories on /shop/) and Discount. One product type has its own clean
URL (/shop/steel/lockers/); two or more stay on the category URL with type=<slug> repeated.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from django.conf import settings
from django.core.paginator import Paginator
from django.http import QueryDict
from django.urls import reverse
from django.utils.text import slugify

from core.home_sample import picture
from core.nav_sample import TOP_LINKS, subcategories
from core.templatetags.money import inr, percent_off

PER_PAGE = 21  # 3 columns x 7 rows

# The five shop categories: slug -> (H1 and title, one short line, meta description).
CATEGORIES = {
    "sofas": (
        "Sofas",
        "Fabric, leatherette and wooden sofas, from single seaters to L-shaped sets.",
        "Shop sofas online: three and two seater sofas, L-shaped sofas, recliners, sofa cum "
        "beds and wooden sofas in fabric and leatherette.",
    ),
    "steel": (
        "Steel furniture",
        "Almirahs, lockers, steel cots and office furniture, built to last.",
        "Shop steel furniture online: one, two and three door almirahs, lockers, racks, "
        "steel cots, bunk beds and office furniture.",
    ),
    "wooden": (
        "Wooden furniture",
        "Dining sets, beds, wardrobes and living room pieces in solid and engineered wood.",
        "Shop wooden furniture online: dining sets, beds, wardrobes, TV units, coffee tables, "
        "bookshelves and more.",
    ),
    "kids": (
        "Kids furniture",
        "Cots, bunk beds, study tables and storage with smooth, rounded edges.",
        "Shop kids furniture online: cots and beds, bunk beds, study tables and storage.",
    ),
    "accessories": (
        "Accessories",
        "Lamps, mirrors, clocks, cushions and rugs to finish a room.",
        "Shop home accessories online: floor, table and pendant lamps, mirrors, wall art, "
        "clocks, cushions and rugs.",
    ),
}
ALL_NAME = "Shop all"
ALL_INTRO = "Sofas, steel and wooden furniture, kids furniture and accessories."
ALL_DESCRIPTION = (
    "Shop furniture online: sofas, steel furniture, wooden furniture, kids furniture and home "
    "accessories."
)

# Colour name -> the square's colour.

# Price steps in rupees, for the price slider and drop-downs. Each listing uses the run from
# the highest step at or below its cheapest product to the lowest step at or above its
# dearest (price_steps()). In the URL the price is price=<min>-<max>, both ends included,
# either end open (price=20000- or price=-50000); any whole number is accepted.
PRICE_LADDER = [
    0, 1000, 2000, 5000, 10000, 15000, 20000, 25000, 30000, 40000, 50000, 75000,
    100000, 150000, 200000, 300000, 500000,
]  # fmt: skip
PRICE_PATTERN = re.compile(r"(\d{0,9})-(\d{0,9})")
# Groups with more options than this show the first ones and "Show all (N)".
SHOW_FIRST = 6
# Discount options: (URL value, option label, chip label). "20% and above" is 20% or more.
DISCOUNTS = [
    ("10", "10% and above", "10% off and above"),
    ("20", "20% and above", "20% off and above"),
    ("30", "30% and above", "30% off and above"),
    ("40", "40% and above", "40% off and above"),
]
# Sample MRPs: every second product, with these discounts in turn (see _sample_mrp()).
SAMPLE_DISCOUNTS = [5, 12, 18, 25, 33, 40, 15, 22, 30, 8, 36, 20]
SORTS = [
    ("featured", "Featured"),
    ("price_asc", "Price low to high"),
    ("price_desc", "Price high to low"),
    ("newest", "Newest"),
]
# The GET parameters that filter or sort. Any of them makes a page noindex.
# Other parameters (the old material, colour, size and availability) are ignored.
FILTER_KEYS = ("price", "type", "discount")
LISTING_KEYS = (*FILTER_KEYS, "sort")

# (name, category, sub-category name, material, colour, size, seats, price, pictures,
#  made to order). Seats only for sofas and dining; the size is then "N seater". Listed in
# "Featured" order; the last ones are the newest.
SAMPLE_PRODUCTS_DATA = [
    # Sofas
    (
        "Three seater fabric sofa, grey",
        "sofas",
        "3 seater sofas",
        "Fabric",
        "Grey",
        None,
        3,
        33999,
        ("p_sofa3.jpg", "living.jpg"),
        False,
    ),
    (
        "Three seater leatherette sofa, brown",
        "sofas",
        "3 seater sofas",
        "Leatherette",
        "Brown",
        None,
        3,
        41500,
        ("p_leather.jpg", "c_sofas.jpg"),
        False,
    ),
    (
        "Two seater fabric sofa, navy",
        "sofas",
        "2 seater sofas",
        "Fabric",
        "Navy",
        None,
        2,
        24999,
        ("p_sofa3.jpg", "c_sofas.jpg"),
        False,
    ),
    (
        "Two seater leatherette sofa, black",
        "sofas",
        "2 seater sofas",
        "Leatherette",
        "Black",
        None,
        2,
        29999,
        ("p_leather.jpg", "living.jpg"),
        False,
    ),
    (
        "Wide lounge chair, mustard velvet",
        "sofas",
        "Single seaters",
        "Fabric",
        "Mustard",
        None,
        1,
        11250,
        ("p_chair.jpg", "living.jpg"),
        False,
    ),
    (
        "Accent armchair, teal fabric",
        "sofas",
        "Single seaters",
        "Fabric",
        "Teal",
        None,
        1,
        9499,
        ("p_chair.jpg", "c_sofas.jpg"),
        False,
    ),
    (
        "L-shaped fabric sofa, beige",
        "sofas",
        "L-shaped sofas",
        "Fabric",
        "Beige",
        None,
        5,
        68999,
        ("p_sofa3.jpg", "living.jpg"),
        True,
    ),
    (
        "L-shaped leatherette sofa, grey",
        "sofas",
        "L-shaped sofas",
        "Leatherette",
        "Grey",
        None,
        6,
        79999,
        ("p_leather.jpg", "c_sofas.jpg"),
        True,
    ),
    (
        "Sofa cum bed, grey fabric",
        "sofas",
        "Sofa cum beds",
        "Fabric",
        "Grey",
        None,
        3,
        27499,
        ("p_sofa3.jpg", "bedroom.jpg"),
        False,
    ),
    (
        "Single recliner, brown leatherette",
        "sofas",
        "Recliners",
        "Leatherette",
        "Brown",
        None,
        1,
        22999,
        ("p_chair.jpg", "living.jpg"),
        False,
    ),
    (
        "Two seater recliner, black leatherette",
        "sofas",
        "Recliners",
        "Leatherette",
        "Black",
        None,
        2,
        45999,
        ("p_leather.jpg", "living.jpg"),
        True,
    ),
    (
        "Carved wooden sofa with cushions",
        "sofas",
        "Wooden sofas",
        "Teak wood",
        "Natural",
        None,
        3,
        86500,
        ("p_leather.jpg", "c_wooden.jpg"),
        True,
    ),
    (
        "Sheesham wood sofa, three seater",
        "sofas",
        "Wooden sofas",
        "Sheesham wood",
        "Brown",
        None,
        3,
        54999,
        ("p_sofa3.jpg", "c_wooden.jpg"),
        False,
    ),
    (
        "Three seater fabric sofa, mustard",
        "sofas",
        "Fabric sofas",
        "Fabric",
        "Mustard",
        None,
        3,
        35999,
        ("p_sofa3.jpg", "living.jpg"),
        False,
    ),
    (
        "Three seater leatherette sofa, tan",
        "sofas",
        "Leatherette sofas",
        "Leatherette",
        "Brown",
        None,
        3,
        38999,
        ("p_leather.jpg", "c_sofas.jpg"),
        False,
    ),
    # Steel furniture
    (
        "One door steel almirah, grey",
        "steel",
        "One door almirahs",
        "Steel",
        "Grey",
        "1 door",
        None,
        9499,
        ("p_almirah.jpg", "c_steel.jpg"),
        False,
    ),
    (
        "Two door steel almirah with locker",
        "steel",
        "Two door almirahs",
        "Steel",
        "Navy",
        "2 door",
        None,
        15299,
        ("p_almirah.jpg", "c_steel.jpg"),
        False,
    ),
    (
        "Two door steel almirah with mirror",
        "steel",
        "Two door almirahs",
        "Steel",
        "White",
        "2 door",
        None,
        16999,
        ("p_almirah.jpg", "bedroom.jpg"),
        False,
    ),
    (
        "Three door steel almirah, grey",
        "steel",
        "Three door almirahs",
        "Steel",
        "Grey",
        "3 door",
        None,
        21999,
        ("p_almirah.jpg", "c_steel.jpg"),
        False,
    ),
    (
        "Steel locker cabinet, grey",
        "steel",
        "Lockers",
        "Steel",
        "Grey",
        "Small",
        None,
        12499,
        ("p_almirah.jpg", "c_steel.jpg"),
        False,
    ),
    (
        "Five shelf steel rack",
        "steel",
        "Racks and shelves",
        "Steel",
        "Grey",
        "5 shelves",
        None,
        5499,
        ("p_shelf.jpg", "c_steel.jpg"),
        False,
    ),
    (
        "Single steel cot, black",
        "steel",
        "Steel cots",
        "Steel",
        "Black",
        "Single",
        None,
        11999,
        ("p_cot.jpg", "bedroom.jpg"),
        False,
    ),
    (
        "Steel bunk bed, navy",
        "steel",
        "Bunk beds",
        "Steel",
        "Navy",
        "Single",
        None,
        19999,
        ("p_cot.jpg", "c_steel.jpg"),
        False,
    ),
    (
        "Four drawer steel filing cabinet",
        "steel",
        "Filing cabinets",
        "Steel",
        "Grey",
        "4 drawers",
        None,
        13499,
        ("p_almirah.jpg", "c_steel.jpg"),
        False,
    ),
    (
        "Steel office table, black top",
        "steel",
        "Office tables",
        "Steel",
        "Black",
        "120 cm",
        None,
        14999,
        ("p_table.jpg", "c_steel.jpg"),
        True,
    ),
    # Wooden furniture
    (
        "Sheesham wood TV unit",
        "wooden",
        "TV units",
        "Sheesham wood",
        "Brown",
        "150 cm",
        None,
        18999,
        ("p_shelf.jpg", "living.jpg"),
        False,
    ),
    (
        "Teak wood coffee table",
        "wooden",
        "Coffee tables",
        "Teak wood",
        "Natural",
        "90 cm",
        None,
        8499,
        ("p_table.jpg", "living.jpg"),
        False,
    ),
    (
        "Shoe rack with seat, white",
        "wooden",
        "Shoe racks",
        "Engineered wood",
        "White",
        "80 cm",
        None,
        5999,
        ("p_shelf.jpg", "c_wooden.jpg"),
        False,
    ),
    (
        "Five tier open bookshelf",
        "wooden",
        "Bookshelves",
        "Engineered wood",
        "Brown",
        "5 shelves",
        None,
        8999,
        ("p_shelf.jpg", "c_wooden.jpg"),
        False,
    ),
    (
        "Four seater wooden dining set",
        "wooden",
        "Dining sets",
        "Teak wood",
        "Natural",
        None,
        4,
        124999,
        ("p_table.jpg", "dining.jpg"),
        True,
    ),
    (
        "Six seater sheesham dining table",
        "wooden",
        "Dining tables",
        "Sheesham wood",
        "Brown",
        None,
        6,
        64999,
        ("p_table.jpg", "dining.jpg"),
        True,
    ),
    (
        "Teak wood dining chairs, set of two",
        "wooden",
        "Dining chairs",
        "Teak wood",
        "Natural",
        None,
        2,
        12999,
        ("p_chair.jpg", "dining.jpg"),
        False,
    ),
    (
        "Queen size sheesham bed",
        "wooden",
        "Beds",
        "Sheesham wood",
        "Brown",
        "Queen",
        None,
        48999,
        ("p_cot.jpg", "bedroom.jpg"),
        False,
    ),
    (
        "Three door wardrobe, walnut",
        "wooden",
        "Wardrobes",
        "Engineered wood",
        "Brown",
        "3 door",
        None,
        58999,
        ("p_almirah.jpg", "bedroom.jpg"),
        True,
    ),
    (
        "Dressing table with mirror",
        "wooden",
        "Dressing tables",
        "Engineered wood",
        "White",
        "90 cm",
        None,
        17999,
        ("p_shelf.jpg", "bedroom.jpg"),
        False,
    ),
    (
        "Bedside table with drawer",
        "wooden",
        "Bedside tables",
        "Teak wood",
        "Natural",
        "45 cm",
        None,
        6499,
        ("p_shelf.jpg", "bedroom.jpg"),
        False,
    ),
    # Kids furniture
    (
        "Kids single cot with two drawers",
        "kids",
        "Cots and beds",
        "Engineered wood",
        "White",
        "Single",
        None,
        18750,
        ("p_cot.jpg", "c_kids.jpg"),
        False,
    ),
    (
        "Wooden bunk bed with ladder",
        "kids",
        "Bunk beds",
        "Teak wood",
        "Natural",
        "Single",
        None,
        32999,
        ("p_cot.jpg", "c_kids.jpg"),
        True,
    ),
    (
        "Kids study table with shelf",
        "kids",
        "Study tables",
        "Engineered wood",
        "White",
        "90 cm",
        None,
        7999,
        ("p_table.jpg", "c_kids.jpg"),
        False,
    ),
    (
        "Toy storage unit, six boxes",
        "kids",
        "Storage",
        "Engineered wood",
        "Teal",
        "6 boxes",
        None,
        5499,
        ("p_shelf.jpg", "c_kids.jpg"),
        False,
    ),
    # Accessories
    (
        "Brass floor lamp with fabric shade",
        "accessories",
        "Floor lamps",
        "Brass",
        "Brass",
        "150 cm",
        None,
        4250,
        ("p_lamp.jpg", "c_acc.jpg"),
        False,
    ),
    (
        "Ceramic table lamp, white",
        "accessories",
        "Table lamps",
        "Ceramic",
        "White",
        "45 cm",
        None,
        2499,
        ("p_lamp.jpg", "living.jpg"),
        False,
    ),
    (
        "Metal pendant lamp, black",
        "accessories",
        "Pendant lamps",
        "Metal",
        "Black",
        "30 cm",
        None,
        3299,
        ("p_lamp.jpg", "dining.jpg"),
        False,
    ),
    (
        "Round wall mirror, brass frame",
        "accessories",
        "Mirrors",
        "Glass",
        "Brass",
        "60 cm",
        None,
        3999,
        ("p_lamp.jpg", "c_acc.jpg"),
        False,
    ),
    (
        "Wooden wall clock",
        "accessories",
        "Clocks",
        "Teak wood",
        "Natural",
        "40 cm",
        None,
        1899,
        ("p_lamp.jpg", "c_acc.jpg"),
        False,
    ),
    (
        "Cotton cushion covers, set of two",
        "accessories",
        "Cushions",
        "Cotton",
        "Mustard",
        "40 cm",
        None,
        999,
        ("p_chair.jpg", "c_acc.jpg"),
        False,
    ),
    (
        "Hand woven jute rug",
        "accessories",
        "Rugs",
        "Jute",
        "Beige",
        "160 × 230 cm",
        None,
        3499,
        ("p_lamp.jpg", "living.jpg"),
        False,
    ),
]


# Sample products, set 2 (static/images/sample/products/, 720 x 720 with 400 and 600 px
# copies): the 30 products of design/QNC-sample-products/products.json, then more with the
# same pictures in another size, version or price (never another colour). One picture
# each, so no hover picture. (picture, name, category, product type, material, colour,
# size, price, MRP): the MRP shows only while SHOW_SAMPLE_CONTENT is True. The product
# type is the file's, matched to a sub-category by SET2_TYPES.
# Three names add what the picture shows (wooden legs, panelled doors, rail headboard),
# because the file's names were already used by three of the first 47.
SET2_PRODUCTS_DATA = [
    (
        "p_sofa3_navy.jpg",
        "Three seater fabric sofa, navy",
        "sofas",
        "3 seater",
        "Fabric",
        "Navy",
        "3 seater",
        34999,
        39999,
    ),
    (
        "p_sofa3_cream.jpg",
        "Three seater fabric sofa, cream",
        "sofas",
        "3 seater",
        "Fabric",
        "Cream",
        "3 seater",
        32999,
        None,
    ),
    (
        "p_sofa3_green.jpg",
        "Three seater fabric sofa, sage green",
        "sofas",
        "3 seater",
        "Fabric",
        "Green",
        "3 seater",
        36499,
        42999,
    ),
    (
        "p_sofa3_rust.jpg",
        "Three seater fabric sofa, rust",
        "sofas",
        "3 seater",
        "Fabric",
        "Rust",
        "3 seater",
        35499,
        None,
    ),
    (
        "p_sofa2_grey.jpg",
        "Two seater fabric sofa, light grey",
        "sofas",
        "2 seater",
        "Fabric",
        "Grey",
        "2 seater",
        23999,
        26999,
    ),
    (
        "p_sofa2_navy.jpg",
        "Two seater fabric sofa with wooden legs, navy",
        "sofas",
        "2 seater",
        "Fabric",
        "Navy",
        "2 seater",
        24999,
        None,
    ),
    (
        "p_sofa1_cream.jpg",
        "Single seater sofa chair, cream",
        "sofas",
        "Single seater",
        "Fabric",
        "Cream",
        "1 seater",
        12999,
        14999,
    ),
    (
        "p_sofa1_rust.jpg",
        "Single seater sofa chair, rust",
        "sofas",
        "Single seater",
        "Fabric",
        "Rust",
        "1 seater",
        12999,
        None,
    ),
    (
        "p_lsofa_grey.jpg",
        "L-shaped fabric sofa with chaise, grey",
        "sofas",
        "L-shaped",
        "Fabric",
        "Grey",
        "4 seater",
        54999,
        64999,
    ),
    (
        "p_velvet_navy.jpg",
        "Curved velvet sofa, navy",
        "sofas",
        "3 seater",
        "Velvet",
        "Navy",
        "3 seater",
        62999,
        None,
    ),
    (
        "p_velvet_green.jpg",
        "Curved velvet sofa, green",
        "sofas",
        "3 seater",
        "Velvet",
        "Green",
        "3 seater",
        62999,
        69999,
    ),
    (
        "p_chair_navy.jpg",
        "Lounge chair, navy",
        "sofas",
        "Single seater",
        "Fabric",
        "Navy",
        "1 seater",
        14499,
        None,
    ),
    (
        "p_alm1_grey.jpg",
        "One door steel almirah, light grey",
        "steel",
        "One door almirah",
        "Steel",
        "Grey",
        "1 door",
        9999,
        10999,
    ),
    (
        "p_alm2_white.jpg",
        "Two door steel almirah, white",
        "steel",
        "Two door almirah",
        "Steel",
        "White",
        "2 doors",
        15499,
        None,
    ),
    (
        "p_alm2_beige.jpg",
        "Two door steel almirah, beige",
        "steel",
        "Two door almirah",
        "Steel",
        "Beige",
        "2 doors",
        15499,
        17499,
    ),
    (
        "p_alm3_grey.jpg",
        "Three door steel almirah with panelled doors, grey",
        "steel",
        "Three door almirah",
        "Steel",
        "Grey",
        "3 doors",
        22999,
        None,
    ),
    (
        "p_alm3_navy.jpg",
        "Three door steel almirah, navy",
        "steel",
        "Three door almirah",
        "Steel",
        "Navy",
        "3 doors",
        23999,
        26999,
    ),
    (
        "p_locker_navy.jpg",
        "Steel locker cabinet, navy",
        "steel",
        "Lockers",
        "Steel",
        "Navy",
        "Small",
        7999,
        None,
    ),
    (
        "p_filing_grey.jpg",
        "Four drawer filing cabinet, grey",
        "steel",
        "Filing cabinets",
        "Steel",
        "Grey",
        "4 drawers",
        13999,
        15999,
    ),
    (
        "p_cot_steel.jpg",
        "Single steel cot with rail headboard, black",
        "steel",
        "Steel cots",
        "Steel",
        "Black",
        "Single",
        10499,
        None,
    ),
    (
        "p_bunk.jpg",
        "Steel bunk bed, slate",
        "steel",
        "Bunk beds",
        "Steel",
        "Slate",
        "Single",
        21999,
        24999,
    ),
    (
        "p_bed_teak.jpg",
        "Queen size teak bed",
        "wooden",
        "Beds",
        "Teak",
        "Teak",
        "Queen",
        48999,
        54999,
    ),
    (
        "p_bed_oak.jpg",
        "Queen size bed with fabric headboard, oak",
        "wooden",
        "Beds",
        "Oak",
        "Oak",
        "Queen",
        42999,
        None,
    ),
    (
        "p_table_oak.jpg",
        "Four seater dining set, oak",
        "wooden",
        "Dining sets",
        "Oak",
        "Oak",
        "4 seater",
        31999,
        35999,
    ),
    (
        "p_table_teak6.jpg",
        "Six seater dining set, teak",
        "wooden",
        "Dining sets",
        "Teak",
        "Teak",
        "6 seater",
        64999,
        None,
    ),
    (
        "p_tv_teak.jpg",
        "TV unit with navy doors, teak",
        "wooden",
        "TV units",
        "Teak",
        "Teak",
        "180 cm",
        21999,
        24999,
    ),
    (
        "p_shelf_teak.jpg",
        "Five shelf bookcase, teak and brass",
        "wooden",
        "Shelves",
        "Teak",
        "Teak",
        "5 shelves",
        11999,
        None,
    ),
    (
        "p_cot_kids_navy.jpg",
        "Kids cot with drawers, white",
        "kids",
        "Kids cots",
        "Engineered wood",
        "White",
        "Single",
        19999,
        22999,
    ),
    (
        "p_lamp_black.jpg",
        "Floor lamp, black",
        "accessories",
        "Lamps",
        "Metal",
        "Black",
        "150 cm",
        4999,
        None,
    ),
    (
        "p_side_table.jpg",
        "Round side table, teak",
        "wooden",
        "Side tables",
        "Teak",
        "Teak",
        "50 cm",
        3999,
        4499,
    ),
    # More, with the same pictures (steel and wooden: at least 24 each).
    (
        "p_alm1_grey.jpg",
        "One door steel almirah, light grey, with locker",
        "steel",
        "One door almirah",
        "Steel",
        "Grey",
        "1 door",
        10999,
        12499,
    ),
    (
        "p_alm2_white.jpg",
        "Two door steel almirah, white, with locker",
        "steel",
        "Two door almirah",
        "Steel",
        "White",
        "2 doors",
        16999,
        None,
    ),
    (
        "p_alm2_beige.jpg",
        "Two door steel almirah, beige, with locker",
        "steel",
        "Two door almirah",
        "Steel",
        "Beige",
        "2 doors",
        16999,
        18999,
    ),
    (
        "p_alm3_grey.jpg",
        "Three door steel almirah with panelled doors, grey, with locker",
        "steel",
        "Three door almirah",
        "Steel",
        "Grey",
        "3 doors",
        24499,
        None,
    ),
    (
        "p_filing_grey.jpg",
        "Four drawer filing cabinet, grey, with central lock",
        "steel",
        "Filing cabinets",
        "Steel",
        "Grey",
        "4 drawers",
        14999,
        16999,
    ),
    (
        "p_cot_steel.jpg",
        "Single steel cot with rail headboard, black, heavy duty",
        "steel",
        "Steel cots",
        "Steel",
        "Black",
        "Single",
        11999,
        None,
    ),
    (
        "p_bed_teak.jpg",
        "King size teak bed",
        "wooden",
        "Beds",
        "Teak",
        "Teak",
        "King",
        56999,
        64999,
    ),
    (
        "p_bed_oak.jpg",
        "King size bed with fabric headboard, oak",
        "wooden",
        "Beds",
        "Oak",
        "Oak",
        "King",
        49999,
        None,
    ),
    (
        "p_tv_teak.jpg",
        "TV unit with navy doors, teak, 150 cm",
        "wooden",
        "TV units",
        "Teak",
        "Teak",
        "150 cm",
        18999,
        20999,
    ),
    (
        "p_tv_teak.jpg",
        "TV unit with navy doors, teak, 210 cm",
        "wooden",
        "TV units",
        "Teak",
        "Teak",
        "210 cm",
        25999,
        None,
    ),
    (
        "p_table_teak6.jpg",
        "Six seater dining set, teak, 200 cm table",
        "wooden",
        "Dining sets",
        "Teak",
        "Teak",
        "6 seater",
        69999,
        79999,
    ),
    (
        "p_table_oak.jpg",
        "Four seater dining set, oak, 120 cm table",
        "wooden",
        "Dining sets",
        "Oak",
        "Oak",
        "4 seater",
        29999,
        None,
    ),
    (
        "p_shelf_teak.jpg",
        "Five shelf bookcase, teak and brass, 90 cm wide",
        "wooden",
        "Shelves",
        "Teak",
        "Teak",
        "5 shelves",
        13999,
        15999,
    ),
    (
        "p_side_table.jpg",
        "Round side table, teak, 60 cm",
        "wooden",
        "Side tables",
        "Teak",
        "Teak",
        "60 cm",
        4999,
        None,
    ),
]

# products.json's product types -> our sub-category slugs. Shelves, Kids cots, Lamps and
# Side tables have no sub-category of the same name: chosen on 21 December 2026. Side tables
# sit in Wooden, Coffee tables, until the client confirms a side tables sub-category.
SET2_TYPES = {
    ("sofas", "3 seater"): "3-seater",
    ("sofas", "2 seater"): "2-seater",
    ("sofas", "Single seater"): "single-seater",
    ("sofas", "L-shaped"): "l-shaped",
    ("steel", "One door almirah"): "one-door-almirahs",
    ("steel", "Two door almirah"): "two-door-almirahs",
    ("steel", "Three door almirah"): "three-door-almirahs",
    ("steel", "Lockers"): "lockers",
    ("steel", "Filing cabinets"): "filing-cabinets",
    ("steel", "Steel cots"): "cots",
    ("steel", "Bunk beds"): "bunk-beds",
    ("wooden", "Beds"): "beds",
    ("wooden", "Dining sets"): "dining-sets",
    ("wooden", "TV units"): "tv-units",
    ("wooden", "Shelves"): "bookshelves",
    ("wooden", "Side tables"): "coffee-tables",
    ("kids", "Kids cots"): "cots-and-beds",
    ("accessories", "Lamps"): "floor-lamps",
}


@dataclass
class SampleProduct:
    name: str
    slug: str
    category: str
    sub: str  # sub-category slug
    material: str
    colour: str
    size: str  # "3 seater" for sofas and dining, otherwise the size label
    seats: int | None
    price: Decimal
    pictures: tuple[str, ...]  # One or two; the second is shown on hover.
    made_to_order: bool
    added: int  # Higher is newer.
    mrp: Decimal | None = None  # Sample MRPs only while SHOW_SAMPLE_CONTENT is True.

    @property
    def discount(self) -> int:
        """floor((mrp - price) / mrp x 100) when the MRP is above the price, else 0."""
        return percent_off(self.mrp, self.price) or 0


def _sub_slug(category, name):
    for (cat, sub), sub_name in subcategories().items():
        if cat == category and sub_name == name:
            return sub
    raise ValueError(f"No sub-category {name!r} in {category!r}")


def _sample_mrp(index, price):
    """A sample MRP for every second product: a discount from SAMPLE_DISCOUNTS, the MRP
    rounded up to the next ₹100 and then lowered while that makes the discount above 40%."""
    if index % 2:
        return None
    wanted = SAMPLE_DISCOUNTS[(index // 2) % len(SAMPLE_DISCOUNTS)]
    exact = price * 100 / (100 - wanted)
    mrp = int(-(-exact // 100) * 100)
    while percent_off(mrp, price) and percent_off(mrp, price) > 40:
        mrp -= 100
    return Decimal(mrp)


def sample_products() -> list[SampleProduct]:
    show_mrp = getattr(settings, "SHOW_SAMPLE_CONTENT", False)
    products = []
    for index, row in enumerate(SAMPLE_PRODUCTS_DATA):
        name, category, sub, material, colour, size, seats, price, pics, mto = row
        products.append(
            SampleProduct(
                name=name,
                slug=slugify(name),
                category=category,
                sub=_sub_slug(category, sub),
                material=material,
                colour=colour,
                size=f"{seats} seater" if seats else size,
                seats=seats,
                price=Decimal(price),
                pictures=pics,
                made_to_order=mto,
                added=index,
                mrp=_sample_mrp(index, price) if show_mrp else None,
            )
        )
    first = len(products)
    for index, row in enumerate(SET2_PRODUCTS_DATA, start=first):
        pic, name, category, kind, material, colour, size, price, mrp = row
        seats = int(size.split()[0]) if category == "sofas" and size.endswith("seater") else None
        products.append(
            SampleProduct(
                name=name,
                slug=slugify(name),
                category=category,
                sub=SET2_TYPES[(category, kind)],
                material=material,
                colour=colour,
                size=size,
                seats=seats,
                price=Decimal(price),
                pictures=(f"products/{pic}",),
                made_to_order=False,
                added=index,
                mrp=Decimal(mrp) if show_mrp and mrp else None,
            )
        )
    return products


# ---------- The listing ----------


@dataclass
class Listing:
    """Everything a listing page shows. S2 returns the same shape."""

    page: object  # A Django Page of card dicts.
    total: int  # Products matching the filters.
    groups: list = field(default_factory=list)  # Filter groups, see _groups().
    chosen: list = field(default_factory=list)  # [{label, group, url}]
    sort: str = "featured"
    is_filtered: bool = False
    filter_count: int = 0
    data: list = field(default_factory=list)  # For the phone panel's live count.
    form_action: str = "/shop/"  # The category URL: the filter form always sends there.
    clear_url: str = "/shop/"  # "Clear all": the category page, keeping the sort.
    keep: list = field(default_factory=list)  # (key, value) for the no-JavaScript sort form.


def parse_price(value):
    """(low, high) from a price value such as "20000-50000", "20000-" or "-50000", with None
    for an open end. None when the value is not valid: not digits and a hyphen, both ends
    open, or the low end above the high end."""
    match = PRICE_PATTERN.fullmatch(value or "")
    if not match or not any(match.groups()):
        return None
    low, high = (int(part) if part else None for part in match.groups())
    if low is not None and high is not None and low > high:
        return None
    return low, high


def price_value(low, high):
    """The URL value for a price range: price_value(20000, None) is "20000-"."""
    if low is None and high is None:
        return ""
    return f"{'' if low is None else low}-{'' if high is None else high}"


def price_label(low, high):
    if low is None:
        return f"Up to {inr(high)}"
    if high is None:
        return f"From {inr(low)}"
    return f"{inr(low)} to {inr(high)}"


def type_options(category):
    """Product type options at this level: (slug, name). A category's sub-categories, or the
    categories on /shop/."""
    if category is None:
        return [(slug, CATEGORIES[slug][0]) for slug, _label in top_links()]
    return sub_links(category)


def chosen_values(params: QueryDict, category=None, sub=None) -> dict[str, list[str]]:
    """The valid values chosen in each group, without repeats. Price keeps the first valid
    value, written one way ("020000-" is "20000-"); discount keeps the first valid value.
    Product types follow the option order; on a sub-category URL the type is that
    sub-category, and any type parameter is ignored."""
    prices = [parse_price(v) for v in params.getlist("price")]
    first_price = next((limits for limits in prices if limits), None)
    discounts = [v for v in params.getlist("discount") if v in {d[0] for d in DISCOUNTS}]
    if sub is not None:
        types = [sub]
    else:
        wanted = set(params.getlist("type"))
        types = [slug for slug, _name in type_options(category) if slug in wanted]
    return {
        "price": [price_value(*first_price)] if first_price else [],
        "type": types,
        "discount": discounts[:1],
    }


def price_steps(products):
    """The price steps for these products (see PRICE_LADDER): at least two."""
    prices = [int(p.price) for p in products]
    if not prices:
        return PRICE_LADDER[:2]
    low = max((s for s in PRICE_LADDER if s <= min(prices)), default=0)
    high = min((s for s in PRICE_LADDER if s >= max(prices)), default=PRICE_LADDER[-1])
    steps = [s for s in PRICE_LADDER if low <= s <= high]
    if len(steps) < 2:
        following = [s for s in PRICE_LADDER if s > steps[0]]
        steps.append(following[0] if following else steps[0] + 1000)
    return steps


def _type_of(product, category):
    return product.category if category is None else product.sub


def _matches(product, chosen, category, skip=None):
    """Whether a product matches every chosen group except skip. Within a group values widen
    the results (OR); groups narrow them (AND)."""
    if skip != "price" and chosen["price"]:
        low, high = parse_price(chosen["price"][0])
        if (low is not None and product.price < low) or (high is not None and product.price > high):
            return False
    if skip != "type" and chosen["type"] and _type_of(product, category) not in chosen["type"]:
        return False
    if skip != "discount" and chosen["discount"]:
        if product.discount < int(chosen["discount"][0]):
            return False
    return True


def _card(product):
    return {
        "name": product.name,
        "url": "#",  # The product page is not built yet.
        "price": product.price,
        "mrp": product.mrp,
        "image": picture(product.pictures[0]),
        "image2": picture(product.pictures[1]) if len(product.pictures) > 1 else None,
        "detail": f"{product.material} · {product.size}",
        "tag": "Made to order" if product.made_to_order else "",
    }


def listing_url(category, types, params, **changes):
    """The URL for a product type choice, keeping price, discount and sort (never the page
    or ignored parameters). One type: its clean URL (/shop/steel/lockers/, or /shop/sofas/
    from /shop/). None: the category page. Two or more: the category URL with type=<slug>
    repeated. changes replaces price, discount or sort (None drops it)."""
    if category is None:
        base = reverse("catalog:shop")
        if len(types) == 1:
            base, types = reverse("catalog:category", args=[types[0]]), []
    else:
        base = reverse("catalog:category", args=[category])
        if len(types) == 1:
            base, types = reverse("catalog:subcategory", args=[category, types[0]]), []
    query = QueryDict(mutable=True)
    if types:
        query.setlist("type", types)
    values = {"price": None, "discount": None, "sort": None}
    chosen = chosen_values(params, category)
    if chosen["price"]:
        values["price"] = chosen["price"][0]
    if chosen["discount"]:
        values["discount"] = chosen["discount"][0]
    if params.get("sort") in dict(SORTS) and params.get("sort") != "featured":
        values["sort"] = params.get("sort")
    values.update(changes)
    for key in ("price", "discount", "sort"):
        if values[key]:
            query[key] = values[key]
    encoded = query.urlencode()
    return base + (f"?{encoded}" if encoded else "")


def _nearest(steps, value):
    """The index of the step nearest to value (the lower one on a tie)."""
    return min(range(len(steps)), key=lambda i: (abs(steps[i] - value), i))


def _price_group(steps_scope, chosen, url):
    """The price slider (static/js/price-slider.js): the steps for the products of the
    chosen types, and each range input's step number (0 to n-1) from the URL. A price that
    is not on a step is used exactly: its handle sits at the nearest step and the exact
    amount goes in data-exact-lo or data-exact-hi, so the label shows it and the URL keeps
    it until that handle is moved. The drop-downs are only for the no-JavaScript
    fallback."""
    steps = price_steps(steps_scope)
    last = len(steps) - 1
    low, high = parse_price(chosen["price"][0]) if chosen["price"] else (None, None)
    low_index = 0 if low is None else _nearest(steps, low)
    high_index = last if high is None else _nearest(steps, high)
    if low is not None and low_index == last:
        low_index = last - 1
    if high is not None and high_index == 0:
        high_index = 1
    if low_index >= high_index:  # The handles never meet or cross.
        if high is None or low_index < last:
            high_index = min(last, low_index + 1)
        low_index = high_index - 1

    def options(values, chosen_value, open_label, open_first):
        amounts = sorted(set(values) | ({chosen_value} if chosen_value is not None else set()))
        rows = [{"value": str(v), "label": inr(v), "selected": v == chosen_value} for v in amounts]
        blank = {"value": "", "label": open_label, "selected": chosen_value is None}
        return [blank, *rows] if open_first else [*rows, blank]

    return {
        "key": "price",
        "label": "Price",
        "kind": "price",
        "chosen": bool(chosen["price"]),
        "clear_url": url(price=None),
        "steps": steps,
        "low_index": low_index,
        "high_index": high_index,
        "last_index": last,
        # Only an amount from the URL that is not on its handle's step.
        "exact_low": low if low is not None and steps[low_index] != low else None,
        "exact_high": high if high is not None and steps[high_index] != high else None,
        # The amounts under the line and in aria-valuetext, as price-slider.js writes them.
        "low_label": inr(steps[low_index] if low is None else low),
        "high_label": inr(steps[high_index] if high is None else high),
        # Where the navy part starts and ends, as shares of the line (--ps-lo-n, --ps-hi-n).
        "low_share": f"{low_index / last:.4f}",
        "high_share": f"{high_index / last:.4f}",
        "min_options": options(steps[1:-1], low, "Min", open_first=True),
        "max_options": options(steps[1:-1], high, "Max", open_first=False),
        "value": chosen["price"][0] if chosen["price"] else "",
    }


def _option_group(key, label, kind, options, chosen, clear_url):
    for index, option in enumerate(options):
        option["extra"] = index >= SHOW_FIRST
    return {
        "key": key,
        "label": label,
        "kind": kind,  # "checkbox" or "radio"
        "options": options,
        "chosen": bool(chosen[key]),
        "clear_url": clear_url,
        "more": len(options) if len(options) > SHOW_FIRST else 0,
        "extra_checked": any(o["checked"] and o["extra"] for o in options),
    }


def _groups(scope, chosen, category, url):
    """The three filter groups: Price, Product type and Discount (hidden when nothing in
    the category has a discount of 10% or more). Counts in a group ignore that group's own
    choice: type counts follow price and discount, discount counts follow price and type."""
    steps_scope = [
        p for p in scope if not chosen["type"] or _type_of(p, category) in chosen["type"]
    ]
    groups = [_price_group(steps_scope or scope, chosen, url)]

    others = [p for p in scope if _matches(p, chosen, category, skip="type")]
    present = {_type_of(p, category) for p in scope}
    type_rows = [
        {
            "value": slug,
            "label": name,
            "count": sum(1 for p in others if _type_of(p, category) == slug),
            "checked": slug in chosen["type"],
        }
        for slug, name in type_options(category)
        if slug in present or slug in chosen["type"]
    ]
    if type_rows:
        groups.append(
            _option_group("type", "Product type", "checkbox", type_rows, chosen, url(types=[]))
        )

    others = [p for p in scope if _matches(p, chosen, category, skip="discount")]
    discount_rows = []
    for value, label, _chip in DISCOUNTS:
        count = sum(1 for p in others if p.discount >= int(value))
        checked = value in chosen["discount"]
        if count or checked:
            discount_rows.append(
                {"value": value, "label": label, "count": count, "checked": checked}
            )
    if any(p.discount >= int(DISCOUNTS[0][0]) for p in scope) and discount_rows:
        groups.append(
            _option_group(
                "discount", "Discount", "radio", discount_rows, chosen, url(discount=None)
            )
        )
    return groups


def list_products(category=None, sub=None, params=None) -> Listing:
    """Filter, sort and page the sample products of a category (all when None). On a
    sub-category URL, sub is the chosen product type. params is request.GET; unknown
    parameters and values are ignored."""
    params = params if params is not None else QueryDict()
    scope = [p for p in sample_products() if category is None or p.category == category]
    chosen = chosen_values(params, category, sub)
    found = [p for p in scope if _matches(p, chosen, category)]

    sort = params.get("sort", "featured")
    if sort not in dict(SORTS):
        sort = "featured"
    if sort == "price_asc":
        found.sort(key=lambda p: (p.price, p.added))
    elif sort == "price_desc":
        found.sort(key=lambda p: (-p.price, p.added))
    elif sort == "newest":
        found.sort(key=lambda p: -p.added)

    def url(types=None, **changes):
        return listing_url(category, chosen["type"] if types is None else types, params, **changes)

    groups = _groups(scope, chosen, category, url)

    chips = []
    names = dict(type_options(category))
    if chosen["price"]:
        label = price_label(*parse_price(chosen["price"][0]))
        chips.append({"label": label, "group": "Price", "url": url(price=None)})
    for slug in chosen["type"]:
        others = [t for t in chosen["type"] if t != slug]
        chips.append({"label": names[slug], "group": "Product type", "url": url(types=others)})
    if chosen["discount"]:
        chip = next(d[2] for d in DISCOUNTS if d[0] == chosen["discount"][0])
        chips.append({"label": chip, "group": "Discount", "url": url(discount=None)})

    keep = [("price", v) for v in chosen["price"]] + [("discount", v) for v in chosen["discount"]]
    if sub is None:
        keep = [("type", t) for t in chosen["type"]] + keep

    page = Paginator([_card(p) for p in found], PER_PAGE).get_page(params.get("page"))
    return Listing(
        page=page,
        total=len(found),
        groups=groups,
        chosen=chips,
        sort=sort,
        is_filtered=bool(chips),
        filter_count=len(chips),
        data=[
            {"price": int(p.price), "type": _type_of(p, category), "discount": p.discount}
            for p in scope
        ],
        form_action=listing_url(category, [], QueryDict()),
        clear_url=listing_url(category, [], QueryDict(), sort=sort if sort != "featured" else None),
        keep=keep,
    )


def top_links():
    """The mega menu's shop categories, in menu order: (slug, menu label)."""
    return [(top["category"], top["label"]) for top in TOP_LINKS if top["category"]]


def sub_links(category):
    """A category's sub-categories in menu order: (slug, name)."""
    return [(sub, name) for (cat, sub), name in subcategories().items() if cat == category]
