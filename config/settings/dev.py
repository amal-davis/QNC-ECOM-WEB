from .base import *

DEBUG = True
SHOW_SAMPLE_CONTENT = env.bool("SHOW_SAMPLE_CONTENT", default=True)
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
