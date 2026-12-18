from .server import *

# Staging differs from production only outside Django: Nginx adds HTTP basic auth and a
# noindex header to every response (deploy/nginx/store-staging.conf).
