"""Limits on log in, register and password reset (PRD ACC-06), and on the Home interior enquiry
form (CON-07), kept in the cache (Redis).

Each limit counts attempts in a fixed window. Keys hold a hash of the email, phone or IP address,
never the value itself. If the cache cannot be reached the limits let people through, so a
Redis outage never stops anyone logging in; a warning is logged, without the email or IP.

The visitor's IP address: behind Nginx on a server, only the X-Real-IP header, which Nginx
always sets to the connecting address (deploy/nginx/store-proxy.conf), replacing any value the
browser sent. Locally, REMOTE_ADDR. X-Forwarded-For is never read.
"""

import hashlib
import logging
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Limit:
    name: str
    tries: int
    seconds: int


LOGIN_EMAIL = Limit("login-email", 5, 15 * 60)  # failed log ins for one email
LOGIN_IP = Limit("login-ip", 20, 15 * 60)  # failed log ins from one address
REGISTER_IP = Limit("register-ip", 10, 60 * 60)
RESET_EMAIL = Limit("reset-email", 3, 60 * 60)
RESET_IP = Limit("reset-ip", 10, 60 * 60)
ENQUIRY_PHONE = Limit("enquiry-phone", 5, 60 * 60)  # accepted enquiries from one number
# Higher per address, because many mobile users share one.
ENQUIRY_IP = Limit("enquiry-ip", 20, 60 * 60)


def client_ip(request) -> str:
    header = "HTTP_X_REAL_IP" if settings.TRUST_X_REAL_IP else "REMOTE_ADDR"
    return request.META.get(header, "").strip() or "unknown"


def _key(limit: Limit, value: str) -> str:
    digest = hashlib.sha256(value.strip().lower().encode()).hexdigest()[:40]
    return f"ratelimit:{limit.name}:{digest}"


def blocked(limit: Limit, value: str) -> bool:
    try:
        return (cache.get(_key(limit, value)) or 0) >= limit.tries
    except Exception:  # noqa: BLE001 - any cache failure lets the visitor through
        log.warning("Rate limit %s not checked: the cache is unavailable.", limit.name)
        return False


def hit(limit: Limit, value: str) -> None:
    key = _key(limit, value)
    try:
        cache.add(key, 0, timeout=limit.seconds)
        cache.incr(key)
    except ValueError:  # the key expired between add and incr
        cache.set(key, 1, timeout=limit.seconds)
    except Exception:  # noqa: BLE001
        log.warning("Rate limit %s not counted: the cache is unavailable.", limit.name)


def clear(limit: Limit, value: str) -> None:
    try:
        cache.delete(_key(limit, value))
    except Exception:  # noqa: BLE001
        log.warning("Rate limit %s not cleared: the cache is unavailable.", limit.name)
