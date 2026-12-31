"""SAMPLE CONTENT FOR THE HOME PAGE. Phase S2 replaces this file with real data.

Everything below is invented sample data for layout only: names, prices, offers, dates and
the estimate. None of it is a real product, price or offer of the business. It is not marked
on the page, except the sample reviews, which carry a "Sample" tag and show only while
SHOW_SAMPLE_CONTENT is True (see SAMPLE_TESTIMONIALS below).

The pictures are sample pictures from the approved home page design, in
static/images/sample/ (see CREDITS.txt there): our own renders, not the client's products or
projects. picture() below gives them only while SHOW_SAMPLE_CONTENT is True, so production never
shows one, on any page; launch_check lists the places that still need a real photo
(core/launch.py). The home page's own pictures are named slots in core/home_pictures.py; the
pictures here are for the other pages and the product cards.

S2 replaces get_home_content() with queries for categories, featured products, the current
offer and room pages, returning the same keys. core.views.home
only calls this function, and each section of the page disappears when its value is empty.
"""

from decimal import Decimal

from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse

from core import home_pictures
from core.tax import CodeType, calculate_gst
from core.templatetags.money import inr

SAMPLE_DIR = "images/sample/"

# The full size of each sample picture, and the smaller widths that
# scripts/build_sample_images.py makes (named <name>-<width>.<ext>).
PICTURES = {
    "slide-1.jpg": (2200, 1050, (800, 1200, 1600)),
    "slide-2.jpg": (2200, 1050, (800, 1200, 1600)),
    "slide-3.jpg": (2200, 1050, (800, 1200, 1600)),
    "slide-1-tall.jpg": (900, 1600, (450, 600)),
    "slide-2-tall.jpg": (900, 1600, (450, 600)),
    "slide-3-tall.jpg": (900, 1600, (450, 600)),
    "c_sofas.jpg": (1300, 1100, (600, 900)),
    "c_steel.jpg": (1100, 820, (400, 700)),
    "c_wooden.jpg": (1100, 820, (400, 700)),
    "c_kids.jpg": (1100, 820, (400, 700)),
    "c_acc.jpg": (1100, 820, (400, 700)),
    "p_sofa3.jpg": (900, 900, (400, 600)),
    "p_almirah.jpg": (900, 900, (400, 600)),
    "p_chair.jpg": (900, 900, (400, 600)),
    "p_table.jpg": (900, 900, (400, 600)),
    "p_cot.jpg": (900, 900, (400, 600)),
    "p_shelf.jpg": (900, 900, (400, 600)),
    "p_leather.jpg": (900, 900, (400, 600)),
    "p_lamp.jpg": (900, 900, (400, 600)),
    "room-1.webp": (1400, 1200, (600, 1000)),
    "room-2.webp": (1400, 1200, (600, 1000)),
    "room-3.webp": (1400, 1200, (600, 1000)),
    "room-4.webp": (1400, 1200, (600, 1000)),
    "kitchen.jpg": (1300, 1000, (600, 900)),
    "bedroom.jpg": (1300, 1000, (600, 900)),
    "dining.jpg": (1300, 1000, (600, 900)),
    "living.jpg": (1452, 840, (600, 900)),
    "showroom.jpg": (2000, 1150, (600, 1000, 1400)),
    # The Home interior pages (content/interiors.py): crops of the kitchen, and the banner's
    # phone picture.
    "k-wide.jpg": (1050, 1050, (600,)),
    "k-island.jpg": (1013, 760, (600,)),
    "k-cabinets.jpg": (795, 600, (400,)),
    "k-tall.jpg": (510, 720, (340,)),
    "k-dining.jpg": (1150, 900, (600,)),
    "slide-3-phone.jpg": (900, 945, (450, 600)),
    # The Contact page's banner on phones: a crop of slide-1.jpg.
    "slide-1-phone.jpg": (900, 625, (450, 600)),
    # Sample product pictures, set 2: the shop listing (catalog/sample.py).
    "products/p_alm1_grey.jpg": (720, 720, (400, 600)),
    "products/p_alm2_beige.jpg": (720, 720, (400, 600)),
    "products/p_alm2_white.jpg": (720, 720, (400, 600)),
    "products/p_alm3_grey.jpg": (720, 720, (400, 600)),
    "products/p_alm3_navy.jpg": (720, 720, (400, 600)),
    "products/p_bed_oak.jpg": (720, 720, (400, 600)),
    "products/p_bed_teak.jpg": (720, 720, (400, 600)),
    "products/p_bunk.jpg": (720, 720, (400, 600)),
    "products/p_chair_navy.jpg": (720, 720, (400, 600)),
    "products/p_cot_kids_navy.jpg": (720, 720, (400, 600)),
    "products/p_cot_steel.jpg": (720, 720, (400, 600)),
    "products/p_filing_grey.jpg": (720, 720, (400, 600)),
    "products/p_lamp_black.jpg": (720, 720, (400, 600)),
    "products/p_locker_navy.jpg": (720, 720, (400, 600)),
    "products/p_lsofa_grey.jpg": (720, 720, (400, 600)),
    "products/p_shelf_teak.jpg": (720, 720, (400, 600)),
    "products/p_side_table.jpg": (720, 720, (400, 600)),
    "products/p_sofa1_cream.jpg": (720, 720, (400, 600)),
    "products/p_sofa1_rust.jpg": (720, 720, (400, 600)),
    "products/p_sofa2_grey.jpg": (720, 720, (400, 600)),
    "products/p_sofa2_navy.jpg": (720, 720, (400, 600)),
    "products/p_sofa3_cream.jpg": (720, 720, (400, 600)),
    "products/p_sofa3_green.jpg": (720, 720, (400, 600)),
    "products/p_sofa3_navy.jpg": (720, 720, (400, 600)),
    "products/p_sofa3_rust.jpg": (720, 720, (400, 600)),
    "products/p_table_oak.jpg": (720, 720, (400, 600)),
    "products/p_table_teak6.jpg": (720, 720, (400, 600)),
    "products/p_tv_teak.jpg": (720, 720, (400, 600)),
    "products/p_velvet_green.jpg": (720, 720, (400, 600)),
    "products/p_velvet_navy.jpg": (720, 720, (400, 600)),
}


def picture(name: str, alt: str = "") -> dict | None:
    """A picture dict for components/image.html: url, srcset, width, height and alt. None while
    SHOW_SAMPLE_CONTENT is False: the one place that keeps every sample picture off production,
    so each page must work without its pictures."""
    if not settings.SHOW_SAMPLE_CONTENT:
        return None
    width, height, smaller = PICTURES[name]
    stem, ext = name.rsplit(".", 1)
    files = [(f"{stem}-{w}.{ext}", w) for w in smaller]
    files.append((name, width))
    return {
        "url": static(SAMPLE_DIR + name),
        "srcset": ", ".join(f"{static(SAMPLE_DIR + f)} {w}w" for f, w in files),
        "width": width,
        "height": height,
        "alt": alt,
    }


def get_home_content() -> dict:
    rooms, shop, slides, paths = _rooms(), _shop_tiles(), _slides(), _paths()
    # The page's first picture loads first; every other one is lazy.
    paths[0]["priority"] = not slides
    return {
        "slides": slides,
        "paths": paths,
        "first_picture": (slides or paths)[0]["picture"],
        "rooms": rooms,
        "rooms_plain": not any(tile["picture"] for tile in rooms),
        "plan_scene": plan_scene(),
        "ranges": shop,
        "ranges_plain": not any(tile["picture"] for tile in shop),
        "products": _products(),
        "offer": _offer(),
        "testimonials": testimonials(),
        "showroom_picture": home_pictures.picture("band-showroom"),
    }


TAGLINE = "Quality Never Compromise"

# The banner slider: each slide's words, link and picture slot. S2: HomeSlide rows (DATA_MODEL),
# which staff order and date.
SLIDES = [
    {
        "slot": "slide-1",
        "title": "Furniture and interiors for the whole home",
        "text": "Order sofas, steel and wooden furniture online, or plan a complete room with us.",
        "button": "Shop all furniture",
        "url_name": ("catalog:shop", []),
    },
    {
        "slot": "slide-2",
        "title": "Steel almirahs for every room",
        "text": "Two and three door almirahs, lockers and storage, in colours that suit your home.",
        "button": "See steel furniture",
        "url_name": ("catalog:category", ["steel"]),
    },
    {
        "slot": "slide-3",
        "title": "Kitchens planned to fit your home",
        "text": "Cabinets, worktops and finishes, measured for your room.",
        "button": "See home interior",
        "url_name": ("content:home_interior", []),
    },
]


def _slides():
    """The slides that have a picture to show. On production that is only QNC's own photos: with
    none, the list is empty and the page has no slider at all."""
    slides = []
    for slide in SLIDES:
        image = home_pictures.picture(slide["slot"])
        if image:
            name, args = slide["url_name"]
            slides.append(slide | {"url": reverse(name, args=args), "picture": image})
    if slides:
        slides[0]["tagline"] = TAGLINE
    return slides


def _paths():
    """Choose your path: two ways in. The words are QNC's to approve (docs/QNC_NEEDS.md)."""
    return [
        {
            "title": "Home interiors",
            "text": "Kitchens, wardrobes and full rooms.",
            "button": "See home interiors",
            "url": reverse("content:home_interior"),
            "picture": home_pictures.picture("hero-interiors"),
        },
        {
            "title": "Shop furniture",
            "text": "Steel and wooden furniture, sofas, kids and accessories.",
            "button": "Shop all furniture",
            "url": reverse("catalog:shop"),
            "picture": home_pictures.picture("hero-shop"),
        },
    ]


def _shop_tiles():
    """Shop by range on the home page, in the menu's order."""
    return [
        {
            "name": name,
            "url": reverse("catalog:category", args=[slug]),
            "picture": home_pictures.picture(f"tile-{slug}"),
        }
        for name, slug in [
            ("Steel furniture", "steel"),
            ("Wooden furniture", "wooden"),
            ("Sofas", "sofas"),
            ("Kids", "kids"),
            ("Accessories", "accessories"),
        ]
    ]


def ranges():
    """The shop's ranges as category panels, on the About page. The first is the large one."""
    shop = "catalog:category"
    return [
        {"name": "Sofas", "url": reverse(shop, args=["sofas"]), "image": picture("c_sofas.jpg")},
        {
            "name": "Steel furniture",
            "url": reverse(shop, args=["steel"]),
            "image": picture("c_steel.jpg"),
        },
        {
            "name": "Wooden furniture",
            "url": reverse(shop, args=["wooden"]),
            "image": picture("c_wooden.jpg"),
        },
        {"name": "Kids", "url": reverse(shop, args=["kids"]), "image": picture("c_kids.jpg")},
        {
            "name": "Accessories",
            "url": reverse(shop, args=["accessories"]),
            "image": picture("c_acc.jpg"),
        },
    ]


# The featured products are sample products from catalog.sample, so each card shows the same
# name, price, MRP, picture and status as its product page (/product/<slug>/). Sample MRPs
# show only while SHOW_SAMPLE_CONTENT is True. No day counts: lead_time_days is empty until
# the client gives it.
FEATURED = [
    "three-seater-fabric-sofa-grey",
    "two-door-steel-almirah-with-locker",
    "wide-lounge-chair-mustard-velvet",
    "four-seater-wooden-dining-set",
    "kids-single-cot-with-two-drawers",
    "five-tier-open-bookshelf",
    "carved-wooden-sofa-with-cushions",
    "brass-floor-lamp-with-fabric-shade",
]


# The home page shows the first four; the empty cart offers them all.
FEATURED_ON_HOME = 4


def _products():
    from catalog import sample

    cards = []
    products = sample.sample_products()
    for slug in FEATURED[:FEATURED_ON_HOME] if products else []:  # none without sample content
        page = sample.product_page(slug, products)
        variant = page.default
        if not variant.available:
            status = "out_of_stock"
        elif variant.made_to_order:
            status = "made_to_order"
        else:
            status = "in_stock"
        cards.append(
            {
                "name": page.product.name,
                "url": sample.product_url(slug),
                "price": variant.price,
                "mrp": variant.mrp,
                "status": status,
                "lead_days": variant.lead_time_days,
                # The name is next to the picture, so the picture needs no alt text of its own.
                "image": picture(page.product.pictures[0]),
            }
        )
    return cards


def _offer():
    """The live offer, one thin line in the shop section. A sample offer, so None (the line is
    hidden) while SHOW_SAMPLE_CONTENT is False. S2: the live Offer."""
    if not settings.SHOW_SAMPLE_CONTENT:
        return None
    return {
        "title": "15% off steel almirahs",
        "until": "until 31 January 2027",
        "button": "See the offer",
        "url": reverse("catalog:offer", args=["steel-almirahs"]),
    }


# The 3D scene's four stages: how many estimate lines each one has (empty room, sofa, sofa chair
# and table, everything). The room picture for stage N is the slot 3d-step-N on the home page,
# and room-N.webp on the Home interior pages.
PLANNER_STAGE_LINES = (0, 1, 3, 4)


def plan_scene() -> dict | None:
    """The home page's 3D scene (templates/home/plan_band.html), or None for the plain band:
    until all four room pictures may be shown. The estimate is always a sample, so it is None
    while SHOW_SAMPLE_CONTENT is False, also with real pictures."""
    rooms = [home_pictures.picture(f"3d-step-{n}") for n in (1, 2, 3, 4)]
    if not all(rooms):
        return None
    return {
        "earlier": rooms[:3],  # shown only with JavaScript, as the visitor scrolls
        "finished": rooms[3],
        "sample": any(room["sample"] for room in rooms),
        "estimate": sample_estimate() if settings.SHOW_SAMPLE_CONTENT else None,
    }


def planner_sample():
    """The room pictures and sample estimate of the Home interior pages' 3D band."""
    alt = "3D view of a living room planned with a sofa, armchair, shelf and coffee table"
    return {
        "image": picture("room-4.webp", alt),
        # The room as it fills up. Shown only with JavaScript, as the visitor scrolls.
        "stages": [picture(f"room-{n}.webp") for n in (1, 2, 3)],
        "estimate": sample_estimate(),
    }


def sample_estimate() -> dict:
    """The sample estimate, whole and at each stage. GST comes from core.tax.calculate_gst (PRD
    section 3, rule 2); the scripts only show these figures. A line's "stage" is the first one
    that has it."""
    lines = [
        ("Curved sofa", Decimal("42000"), "9401"),
        ("Lounge chair", Decimal("9500"), "9401"),
        ("Coffee table", Decimal("6500"), "9403"),
        ("Shelf, sideboard, lamp", Decimal("21500"), "9403"),
    ]
    gst_rate = Decimal("18")
    stages = []
    for count in PLANNER_STAGE_LINES:
        result = _sample_gst(lines[:count], gst_rate)
        stages.append(
            {
                "lines": count,
                "gst": inr(result["gst"]),
                "total": inr(result["total"]),
                "total_value": int(result["total"]),
            }
        )
    final = _sample_gst(lines, gst_rate)
    return {
        "lines": [
            {
                "label": label,
                "amount": amount,
                "stage": next(n for n, c in enumerate(PLANNER_STAGE_LINES, 1) if c > index),
            }
            for index, (label, amount, _) in enumerate(lines)
        ],
        "gst_rate": gst_rate,
        "gst": final["gst"],
        "total": final["total"],
        "stages": stages,
    }


def _sample_gst(lines, gst_rate):
    """GST on sample estimate lines (prices before tax), in the seller's own state."""
    if not lines:
        return {"gst": Decimal("0"), "total": Decimal("0")}
    result = calculate_gst(
        [
            {
                "unit_price": amount,
                "quantity": 1,
                "hsn_code": hsn,
                "code_type": CodeType.HSN,
                "gst_rate": gst_rate,
                "price_includes_tax": False,
            }
            for _, amount, hsn in lines
        ],
        settings.SELLER_STATE_CODE,
    )
    return {"gst": result.tax_total, "total": result.total}


def _rooms():
    """Interiors, room by room: each tile opens its room page (/home-interior/<room>/)."""
    return [
        {
            "name": name,
            "url": reverse("content:home_interior_room", args=[slug]),
            "picture": home_pictures.picture(slot),
        }
        for name, slug, slot in [
            ("Kitchen", "kitchen", "tile-kitchen"),
            ("Bedroom", "bedroom", "tile-bedroom"),
            ("Dining", "dining", "tile-dining"),
            ("Living room", "living-room", "tile-living"),
        ]
    ]


def showroom_image():
    """The "Visit our showroom" picture on Home interior, Contact and About: a sample until
    the client sends a photo of the real showroom. Its alt text is empty,
    because the section heading already says what it is. The address, hours and phone come
    from SiteSettings, not from here."""
    return picture("showroom.jpg")


# SAMPLE REVIEWS: invented placeholders for layout only, never real customers. Each is marked
# is_sample, shows a "Sample" tag on the page, and appears only while SHOW_SAMPLE_CONTENT is
# True (dev and staging; production refuses it). S2 adds the real reviews (Testimonial,
# DATA_MODEL.md section 9), added by staff only with the customer's permission.
SAMPLE_TESTIMONIALS = [
    (
        "Anjali R.",
        "Three seater fabric sofa",
        "Thrissur",
        5,
        "The sofa looked exactly like the photos and the fabric feels good. Delivery was on the "
        "day they told us, and they set it up in our living room.",
    ),
    (
        "Mohammed S.",
        "Two door steel almirah",
        "Kozhikode",
        5,
        "Strong almirah with a proper locker. The staff helped us pick a colour that matched our "
        "bedroom.",
    ),
    (
        "Divya and Sanjay",
        "Modular kitchen",
        "Kochi",
        5,
        "They measured our kitchen, showed us the design first and explained every cost before "
        "starting. The kitchen was finished as planned.",
    ),
    (
        "Joseph K.",
        "Teak dining set",
        "Kottayam",
        4,
        "Good quality wood and finish. It took a little longer than expected because it was made "
        "to order, but they kept us informed.",
    ),
    (
        "Fathima N.",
        "Kids cot with drawers",
        "Malappuram",
        5,
        "The drawers are very useful and the edges are smooth, which matters with small children.",
    ),
    (
        "Rajesh P.",
        "Bedroom interior",
        "Thiruvananthapuram",
        4,
        "We visited the showroom first and saw the finishes in person. The wardrobe and bed came "
        "out well.",
    ),
]


def sample_testimonials() -> list[dict]:
    return [
        {
            "name": name,
            "initial": name[0],
            "product": product,
            "town": town,
            "rating": rating,
            "stars": [n <= rating for n in range(1, 6)],
            "text": text,
            "is_sample": True,
        }
        for name, product, town, rating, text in SAMPLE_TESTIMONIALS
    ]


def real_testimonials() -> list[dict]:
    """Published real reviews, in the same shape. None until S2 adds Testimonial."""
    return []


def testimonials() -> list[dict]:
    """Real reviews, then the samples while SHOW_SAMPLE_CONTENT is True. With the setting
    False (production) and no real reviews, this is empty and the section is hidden."""
    reviews = real_testimonials()
    if settings.SHOW_SAMPLE_CONTENT:
        reviews = reviews + sample_testimonials()
    return reviews
