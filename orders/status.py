"""What the customer sees of an order's status (PRD ORD-01 to ORD-03; docs/DESIGN.md §8.11).

The statuses are ORD-01's: pending_payment, confirmed, processing, dispatched, delivered and
cancelled. The timeline shows Order placed, Confirmed, Processing, Dispatched and Delivered.
Processing is "In production" for an order with made-to-order items and "Being prepared"
otherwise. There is no "Out for delivery" status. Cancelled is shown on its own.
"""

from datetime import datetime

from core.numbering import INDIA

STEPS = ["placed", "confirmed", "processing", "dispatched", "delivered"]
# Order history: each status's badge (components/badge.html), as (tone, icon). The word is
# current_label, so the colour is never the only sign.
BADGES = {
    "pending_payment": ("note", "clock"),
    "confirmed": ("neutral", "check"),
    "processing": ("amber", "box"),
    "dispatched": ("navy", "truck"),
    "delivered": ("success", "success"),
    "cancelled": ("error", "close"),
}
FINISHED = ("delivered", "cancelled")  # no progress line and nothing left to track


def processing_label(made_to_order: bool) -> str:
    return "In production" if made_to_order else "Being prepared"


def _label(key, order) -> str:
    return {
        "placed": "Order placed",
        "confirmed": "Confirmed",
        "processing": processing_label(order["made_to_order"]),
        "dispatched": "Dispatched",
        "delivered": "Delivered",
        "cancelled": "Cancelled",
        "pending_payment": "Pending payment",
    }[key]


def _detail(key, order) -> str:
    if key == "confirmed":
        return "Payment received."
    if key == "processing":
        if order["made_to_order"]:
            return "Your made-to-order items are being made."
        return "We're getting your order ready."
    if key == "dispatched" and order.get("courier"):
        detail = f"With {order['courier']}"
        if order.get("tracking_number"):
            detail += f", tracking number {order['tracking_number']}"
        return detail + "."
    return ""


def current_label(order) -> str:
    return _label(order["status"], order)


def badge(order) -> dict:
    tone, icon = BADGES[order["status"]]
    return {"text": current_label(order), "tone": tone, "icon": icon}


def india_time(value: str) -> datetime:
    """A stored date and time (ISO text, in any time zone) in India's time. Every date shown to
    the customer comes from here, so an evening in UTC is the next day in India."""
    return datetime.fromisoformat(value).astimezone(INDIA)


def happened_at(key, order) -> datetime | None:
    """When the order reached a status, or None."""
    for event in order["events"]:
        if event["status"] == key:
            return india_time(event["at"])
    return None


def headline(order) -> dict:
    """The tracking page's sentence under the status ("say") and its label ("tag", may be
    empty). Only what is known: no promised dates."""
    status = order["status"]
    at = happened_at(status, order)
    on = f" on {at.day} {at:%B %Y}" if at else ""
    made = order["made_to_order"]
    if status == "processing" and made:
        return {
            "say": "Your made-to-order items are being made. "
            "We'll confirm the delivery date with you.",
            "tag": "Made to order",
        }
    if status == "dispatched":
        say = f"Your order was dispatched{on}."
        if order.get("tracking_number"):
            say += " Use the courier's tracking number below to follow it."
        return {"say": say, "tag": "On the way"}
    return {
        "pending_payment": {"say": "We're waiting for your payment.", "tag": ""},
        "confirmed": {"say": "Your payment is received and your order is confirmed.", "tag": ""},
        "processing": {"say": "We're getting your order ready.", "tag": ""},
        "delivered": {"say": f"Your order was delivered{on}.", "tag": "Delivered"},
        "cancelled": {"say": f"This order was cancelled{on}.", "tag": "Cancelled"},
    }[status]


def timeline(order) -> dict:
    """The steps for the tracking page: each with its label, "done", "current" or "upcoming",
    the date it happened and a detail line. A cancelled order lists only the steps it reached,
    and its cancellation on its own."""
    at = {event["status"]: india_time(event["at"]) for event in order["events"]}
    at.setdefault("placed", india_time(order["placed_at"]))
    status = order["status"]
    cancelled = status == "cancelled"
    reached = 0 if status == "pending_payment" else STEPS.index(status) if not cancelled else -1
    steps = []
    for index, key in enumerate(STEPS):
        if cancelled:
            if key not in at:
                continue
            state = "done"
        elif index < reached:
            state = "done"
        elif index == reached:
            state = "current"
        else:
            state = "upcoming"
        steps.append(
            {
                "key": key,
                "label": _label(key, order),
                "state": state,
                "at": at.get(key) if state != "upcoming" else None,
                "detail": _detail(key, order) if state != "upcoming" else "",
            }
        )
    return {
        "steps": steps,
        # How far along the progress line is, 0 to 1. A cancelled order's steps are all done.
        "share": f"{reached / (len(STEPS) - 1):g}" if not cancelled else "1",
        "cancelled": {"at": at.get("cancelled")} if cancelled else None,
    }


def mask_phone(phone: str) -> str:
    """+919876543210 as "+91 98•••••210": enough to recognise, not enough to copy."""
    digits = phone[3:] if phone.startswith("+91") else phone
    if len(digits) != 10:
        return "•" * len(digits)
    return f"+91 {digits[:2]}{'•' * 5}{digits[-3:]}"
