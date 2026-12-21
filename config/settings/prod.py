from .server import *

# Sample content (such as the home page's sample reviews) must never go live. Production
# refuses to start if SHOW_SAMPLE_CONTENT is set to True.
SHOW_SAMPLE_CONTENT = env.bool("SHOW_SAMPLE_CONTENT", default=False)
if SHOW_SAMPLE_CONTENT:
    raise ImproperlyConfigured(
        "SHOW_SAMPLE_CONTENT must be False in production: sample reviews must never go live."
    )
