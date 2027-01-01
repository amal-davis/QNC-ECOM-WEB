"""The "Plan your space in 3D" scene (docs/DESIGN.md section 8.1.1): which room pictures and
which sample estimate a page shows. The home page, Home interior, its room pages and About use it
through templates/components/plan_scene.html, static/css/plan-scene.css and
static/js/plan-scene.js.

A set is four pictures of one room, from empty to finished, in the slots of core.home_pictures:

  "any"                                    the general set, 3d-step-1 to 3d-step-4
  "kitchen", "bedroom", "dining", "living" a room's own set, 3d-kitchen-step-1 and so on

A room's own set is used only when all four of its pictures may show; until then its page has the
general set, with the general estimate. The general pictures are of a living room, so the living
room page uses them as its own set, with its own estimate and wording.

Without a complete general set there is no scene: the page shows the plain band.

SAMPLE PRICES. The estimates only show how the planner works, so there is none while
SHOW_SAMPLE_CONTENT is False, also with real pictures. GST comes from core.tax.calculate_gst (PRD
section 3, rule 2), and every stage is worked out here: the script only shows these figures.
"""

from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from core import home_pictures
from core.home_pictures import ANY_ROOM, GENERAL_ROOM
from core.tax import CodeType, calculate_gst
from core.templatetags.money import inr

STAGES = (1, 2, 3, 4)
GST_RATE = Decimal("18")
# The sets whose room has the floor and framing that the amber size lines (4.4 m x 3.8 m) are
# drawn for. Take a set out if its pictures are replaced by ones of another room or camera.
SIZED = (ANY_ROOM, "kitchen", "bedroom", "dining")


@dataclass(frozen=True)
class Line:
    """One sample item: its price before GST, and the first stage whose picture has it."""

    label: str
    amount: Decimal
    hsn: str
    stage: int


GENERAL = (
    Line("Curved sofa", Decimal("42000"), "9401", 2),
    Line("Lounge chair", Decimal("9500"), "9401", 3),
    Line("Coffee table", Decimal("6500"), "9403", 3),
    Line("Shelf, sideboard, lamp", Decimal("21500"), "9403", 4),
)
ESTIMATES = {
    ANY_ROOM: GENERAL,
    "kitchen": (
        Line("Base cabinets (L-shape)", Decimal("72000"), "9403", 2),
        Line("Worktop", Decimal("28500"), "9403", 2),
        Line("Tall unit", Decimal("24000"), "9403", 2),
        Line("Wall cabinets and shelves", Decimal("34000"), "9403", 3),
        Line("Chimney hood", Decimal("16500"), "8414", 3),
        Line("Island with three stools", Decimal("45000"), "9403", 4),
    ),
    "bedroom": (
        Line("Queen bed with headboard", Decimal("38500"), "9403", 2),
        Line("Bedside tables (pair)", Decimal("12000"), "9403", 2),
        Line("Three-door wardrobe", Decimal("42000"), "9403", 3),
        Line("Rug", Decimal("8500"), "5703", 4),
        Line("Bedside lamps (pair)", Decimal("4800"), "9405", 4),
        Line("Bench", Decimal("9200"), "9401", 4),
    ),
    "dining": (
        Line("Six-seater dining table", Decimal("36000"), "9403", 2),
        Line("Dining chairs (set of 6)", Decimal("33000"), "9401", 2),
        Line("Sideboard", Decimal("24500"), "9403", 3),
        Line("Rug", Decimal("8500"), "5703", 4),
        Line("Pendant lights (pair)", Decimal("6500"), "9405", 4),
    ),
    # The same pictures, so the same figures.
    "living": (Line("Sofa and rug", Decimal("42000"), "9401", 2), *GENERAL[1:]),
}


def plan_scene(room: str = ANY_ROOM) -> dict | None:
    """The scene for a room's page, or for "any" room. None: the plain band."""
    for name in dict.fromkeys((room, ANY_ROOM)):
        pictures = [home_pictures.picture(slot) for slot in home_pictures.scene_slots(name)]
        if all(pictures):
            # Whose estimate and wording: the living room's too when it shows the general set.
            shown = room if room == GENERAL_ROOM else name
            return {
                "set": shown,
                "earlier": pictures[:3],  # shown only with JavaScript, as the visitor scrolls
                "finished": pictures[3],
                "sample": any(picture["sample"] for picture in pictures),
                "size": name in SIZED,
                "estimate": sample_estimate(shown) if settings.SHOW_SAMPLE_CONTENT else None,
            }
    return None


def sample_estimate(name: str = ANY_ROOM) -> dict:
    """A set's sample estimate: whole, and its GST and total at each stage."""
    lines = ESTIMATES[name]
    stages = []
    for stage in STAGES:
        gst, total = _gst([line for line in lines if line.stage <= stage])
        stages.append({"gst": inr(gst), "total": inr(total), "total_value": int(total)})
    gst, total = _gst(lines)
    return {
        "lines": [
            {"label": line.label, "amount": line.amount, "stage": line.stage} for line in lines
        ],
        "gst_rate": GST_RATE,
        "gst": gst,
        "total": total,
        "stages": stages,
    }


def _gst(lines) -> tuple[Decimal, Decimal]:
    """GST and total of these lines, in the seller's own state."""
    if not lines:
        return Decimal("0"), Decimal("0")
    result = calculate_gst(
        [
            {
                "unit_price": line.amount,
                "quantity": 1,
                "hsn_code": line.hsn,
                "code_type": CodeType.HSN,
                "gst_rate": GST_RATE,
                "price_includes_tax": False,
            }
            for line in lines
        ],
        settings.SELLER_STATE_CODE,
    )
    return result.tax_total, result.total
