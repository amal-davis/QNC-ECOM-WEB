from .server import *

# Apart from SHOW_SAMPLE_CONTENT below, staging differs from production only outside Django:
# Nginx adds HTTP basic auth and a noindex header to every response
# (deploy/nginx/store-staging.conf).

# Sample content (such as the home page's sample reviews) shows on staging unless it is
# turned off. Production never shows it (prod.py).
SHOW_SAMPLE_CONTENT = env.bool("SHOW_SAMPLE_CONTENT", default=True)
