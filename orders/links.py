"""Order page links (docs/DESIGN.md §8.10): /order/<uuid>/?t=<signed token>.

Order numbers are never in URLs. The token is the order's UUID signed with
django.core.signing (with a timestamp), valid for 30 days, so nobody can open an order by
guessing or changing a link. The signed-in owner needs no token (orders.views._open_order).
S3: the same links for real orders (Order.uuid, DATA_MODEL.md section 6), and the pay page
/checkout/pay/<uuid>/ (PRD page 13).
"""

from urllib.parse import urlencode

from django.core import signing
from django.urls import reverse

SALT = "orders.order-link"
MAX_AGE = 30 * 24 * 60 * 60  # 30 days, in seconds


def order_token(order_uuid) -> str:
    return signing.dumps(str(order_uuid), salt=SALT)


def token_ok(order_uuid, token) -> bool:
    """True for a token made for this UUID less than 30 days ago. A changed, expired or
    other order's token is refused."""
    if not token:
        return False
    try:
        return signing.loads(token, salt=SALT, max_age=MAX_AGE) == str(order_uuid)
    except signing.BadSignature:  # includes SignatureExpired
        return False


def order_url(order_uuid, status=False) -> str:
    """The order page: the confirmation, or with status=True the tracking result."""
    query = {"t": order_token(order_uuid)}
    if status:
        query["view"] = "status"
    return f"{reverse('orders:order', args=[order_uuid])}?{urlencode(query)}"
