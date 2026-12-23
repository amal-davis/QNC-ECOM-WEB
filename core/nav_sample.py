"""SAMPLE MENU DATA for the header's mega menu and the phone drawer. Phase S2 replaces it.

In S2 the menu comes from the Category model: the top categories in order, their
sub-categories grouped by Category.menu_group and ordered by Category.menu_order
(docs/DATA_MODEL.md section 4). Until then, the top links, groups, sub-categories and
feature pictures are here, and nowhere else. The sub-category and room pages show the
"being prepared" page until S2.

get_menu() returns the same shape S2 must return. Templates never build menu links
themselves.
"""

from django.urls import reverse
from django.utils.text import slugify

from core.home_sample import picture

# Each top link: key, full name, short name for the one-row header (as parts: the text and
# whether it is hidden from sight, so screen readers still hear the full name), the link,
# and its panel: groups of (heading, [names]), the feature picture and its "Shop all" link.
# Offers has no panel.
TOP_LINKS = [
    {
        "key": "steel",
        "label": "Steel furniture",
        "short": [("Steel", False), (" furniture", True)],
        "url_name": ("catalog:category", ["steel"]),
        "category": "steel",
        "groups": [
            (
                "Storage",
                [
                    "One door almirahs",
                    "Two door almirahs",
                    "Three door almirahs",
                    "Lockers",
                    "Racks and shelves",
                ],
            ),
            ("Bedroom", ["Steel cots", "Bunk beds"]),
            ("Office", ["Filing cabinets", "Office tables", "Office chairs"]),
        ],
        "image": "c_steel.jpg",
        "all_label": "Shop all steel furniture",
        "all_url_name": ("catalog:category", ["steel"]),
    },
    {
        "key": "wooden",
        "label": "Wooden furniture",
        "short": [("Wooden", False), (" furniture", True)],
        "url_name": ("catalog:category", ["wooden"]),
        "category": "wooden",
        "groups": [
            ("Living", ["TV units", "Coffee tables", "Shoe racks", "Bookshelves"]),
            ("Dining", ["Dining sets", "Dining tables", "Dining chairs"]),
            ("Bedroom", ["Beds", "Wardrobes", "Dressing tables", "Bedside tables"]),
        ],
        "image": "c_wooden.jpg",
        "all_label": "Shop all wooden furniture",
        "all_url_name": ("catalog:category", ["wooden"]),
    },
    {
        "key": "sofas",
        "label": "Sofas",
        "short": [("Sofas", False)],
        "url_name": ("catalog:category", ["sofas"]),
        "category": "sofas",
        "groups": [
            (
                "By size",
                ["3 seater sofas", "2 seater sofas", "Single seaters", "L-shaped sofas"],
            ),
            ("By type", ["Sofa cum beds", "Recliners", "Wooden sofas"]),
            ("By material", ["Fabric sofas", "Leatherette sofas"]),
        ],
        "image": "c_sofas.jpg",
        "all_label": "Shop all sofas",
        "all_url_name": ("catalog:category", ["sofas"]),
    },
    {
        "key": "kids",
        "label": "Kids",
        "short": [("Kids", False)],
        "url_name": ("catalog:category", ["kids"]),
        "category": "kids",
        # One group without a heading.
        "groups": [("", ["Cots and beds", "Bunk beds", "Study tables", "Storage"])],
        "image": "c_kids.jpg",
        "all_label": "Shop all kids furniture",
        "all_url_name": ("catalog:category", ["kids"]),
    },
    {
        "key": "accessories",
        "label": "Accessories",
        "short": [("Accessories", False)],
        "url_name": ("catalog:category", ["accessories"]),
        "category": "accessories",
        "groups": [
            ("Lighting", ["Floor lamps", "Table lamps", "Pendant lamps"]),
            ("Decor", ["Mirrors", "Wall art", "Clocks"]),
            ("Soft furnishings", ["Cushions", "Rugs"]),
        ],
        "image": "c_acc.jpg",
        "all_label": "Shop all accessories",
        "all_url_name": ("catalog:category", ["accessories"]),
    },
    {
        "key": "interior",
        "label": "Home interior",
        "short": [("Home ", True), ("Interiors", False)],
        "url_name": ("content:home_interior", []),
        # Not a shop category: its groups are built in _interior_groups().
        "category": None,
        "groups": None,
        "image": "kitchen.jpg",
        "all_label": "See all home interior",
        "all_url_name": ("content:home_interior", []),
    },
    {
        "key": "offers",
        "label": "Offers",
        "short": [("Offers", False)],
        "url_name": ("catalog:offers", []),
        "category": None,
        "groups": [],
        "image": None,
    },
]

# Interior rooms: the name and the slug of /home-interior/<room>/ (PRD page 5).
ROOMS = [
    ("Kitchen", "kitchen"),
    ("Bedroom", "bedroom"),
    ("Dining", "dining"),
    ("Living room", "living-room"),
]

# The 3D link's short name in the one-row header.
PLANNER_SHORT = [("Plan", False), (" your space", True), (" in 3D", False)]


# Sub-category slugs never repeat their category: /shop/sofas/3-seater/, not
# /shop/sofas/3-seater-sofas/. Names not listed here use slugify(name). "Sofa cum beds" keeps
# its whole name: "sofa cum bed" is the product's own name, and "cum-beds" would mean nothing.
SHORT_SLUGS = {
    ("steel", "Steel cots"): "cots",
    ("sofas", "3 seater sofas"): "3-seater",
    ("sofas", "2 seater sofas"): "2-seater",
    ("sofas", "Single seaters"): "single-seater",
    ("sofas", "L-shaped sofas"): "l-shaped",
    ("sofas", "Wooden sofas"): "wooden",
    ("sofas", "Fabric sofas"): "fabric",
    ("sofas", "Leatherette sofas"): "leatherette",
}


def subcategory_slug(category: str, name: str) -> str:
    return SHORT_SLUGS.get((category, name), slugify(name))


def subcategories() -> dict[tuple[str, str], str]:
    """Every sample sub-category: (category slug, sub-category slug) -> its name."""
    found = {}
    for top in TOP_LINKS:
        for _, names in top["groups"] or []:
            for name in names:
                found[(top["category"], subcategory_slug(top["category"], name))] = name
    return found


def rooms() -> dict[str, str]:
    """Interior room slug -> room name."""
    return {slug: name for name, slug in ROOMS}


def _url(name_and_args):
    name, args = name_and_args
    return reverse(name, args=args)


def _interior_groups(planner_url):
    return [
        {
            "heading": "Rooms",
            "links": [
                {"label": name, "url": reverse("content:home_interior_room", args=[slug])}
                for name, slug in ROOMS
            ],
        },
        {
            "heading": "Plan your room",
            "links": [
                # The planner rule (core.planner_cta): /#design-3d while the planner is off.
                {"label": "Plan your space in 3D", "url": planner_url},
                # The enquiry form on the Home interior page.
                {
                    "label": "Book a consultation",
                    "url": f"{reverse('content:home_interior')}#enquiry",
                },
            ],
        },
    ]


def get_menu(planner_url: str) -> list[dict]:
    """The top links in order, each with: key, label, short (parts), url, and for a panel
    groups [{heading, links [{label, url}]}], image (a picture dict) and all_label, all_url.
    Offers has no panel (groups is empty)."""
    menu = []
    for top in TOP_LINKS:
        item = {
            "key": top["key"],
            "label": top["label"],
            "short": [{"text": text, "hidden": hidden} for text, hidden in top["short"]],
            "url": _url(top["url_name"]),
            "groups": [],
        }
        if top["groups"] is None:
            item["groups"] = _interior_groups(planner_url)
        else:
            for heading, names in top["groups"]:
                item["groups"].append(
                    {
                        "heading": heading,
                        "links": [
                            {
                                "label": name,
                                "url": reverse(
                                    "catalog:subcategory",
                                    args=[top["category"], subcategory_slug(top["category"], name)],
                                ),
                            }
                            for name in names
                        ],
                    }
                )
        if item["groups"]:
            item["image"] = picture(top["image"])
            item["all_label"] = top["all_label"]
            item["all_url"] = _url(top["all_url_name"])
        menu.append(item)
    return menu


def planner_short():
    return [{"text": text, "hidden": hidden} for text, hidden in PLANNER_SHORT]
