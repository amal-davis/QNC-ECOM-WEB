"""Units of quantity for order lines (INTEGRATION.md C2).

`create_order` uses this list in S3. Adding a unit is a contract change, so agree it with
Akhil first.
"""

from django.db import models


class Unit(models.TextChoices):
    NOS = "nos", "Numbers"
    RFT = "rft", "Running feet"
    SQFT = "sqft", "Square feet"
    SET = "set", "Sets"


DEFAULT_UNIT = Unit.NOS
# What the shop's pages sell by. Products sold by running or square feet are for the 3D planner
# only (docs/S2_PLAN.md, decision 6).
SHOP_UNITS = (Unit.NOS, Unit.SET)
