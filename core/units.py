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
