from .server import *

# Sample content (such as the home page's sample reviews) must never go live. Production
# refuses to start if SHOW_SAMPLE_CONTENT is set to True.
SHOW_SAMPLE_CONTENT = env.bool("SHOW_SAMPLE_CONTENT", default=False)
if SHOW_SAMPLE_CONTENT:
    raise ImproperlyConfigured(
        "SHOW_SAMPLE_CONTENT must be False in production: sample reviews must never go live."
    )

# The real catalogue may not go live yet: until S2 milestones 6 and 7 the product page, search and
# cart don't read it, and milestone 12 checks the real products first (docs/S2_PLAN.md section 5).
if CATALOGUE_SOURCE == "database":
    raise ImproperlyConfigured(
        "CATALOGUE_SOURCE can't be database in production yet: S2 milestone 12 allows it."
    )
