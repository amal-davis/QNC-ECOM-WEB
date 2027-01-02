"""The rules for store SKUs (DATA_MODEL.md section 4, "SkuRegistry"; INTEGRATION.md C12).

A SKU is capital letters, digits and hyphens. It is never changed for the person who typed it:
the planner sends SKUs exactly as stored, so "stl-0017" is an error, not "STL-0017".
"""

import re

MAX_LENGTH = 64
PATTERN = re.compile(r"[A-Z0-9]+(-[A-Z0-9]+)*")
# The planner's own sample data, which "planner_load_placeholders --remove" finds by these.
RESERVED_PREFIXES = ("PH-", "SAMPLE-")


def sku_error(code) -> str | None:
    """Why this can't be the SKU of a product or variant, or None if it can."""
    if not isinstance(code, str) or not code:
        return "Enter a SKU."
    if len(code) > MAX_LENGTH:
        return f"A SKU has at most {MAX_LENGTH} characters. This one has {len(code)}."
    for prefix in RESERVED_PREFIXES:
        if code.upper().startswith(prefix):
            return (
                f"SKUs can't start with {prefix} because it is kept for the 3D planner's samples."
            )
    if not PATTERN.fullmatch(code):
        return (
            "Use capital letters, digits and single hyphens between them, such as SOF-0012-GRY. "
            "No spaces or small letters."
        )
    return None
