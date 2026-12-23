"""The Nginx site (deploy/nginx/): what it compresses. Nginx itself checks the syntax, on the
server (docs/DEPLOYMENT.md section 13)."""

import re
from pathlib import Path

from django.conf import settings

SITE = Path(settings.BASE_DIR) / "deploy" / "nginx" / "store-staging.conf"


def site():
    """The file without its comments."""
    return re.sub(r"#.*", "", SITE.read_text(encoding="utf-8"))


def static_block():
    return re.search(r"location /static/ \{(.*?)\}", site(), flags=re.S).group(1)


def test_static_text_files_are_compressed():
    block = static_block()
    assert "gzip on;" in block and "gzip_vary on;" in block
    types = re.search(r"gzip_types ([^;]+);", block).group(1).split()
    assert types == ["text/css", "application/javascript", "image/svg+xml", "application/json"]
    assert int(re.search(r"gzip_min_length (\d+);", block).group(1)) >= 256


def test_pages_are_never_compressed():
    """BREACH: a compressed page with a CSRF token can leak it."""
    outside = site().replace(static_block(), "")
    assert re.findall(r"gzip\w*[^;]*;", outside) == ["gzip off;"]
    https = site().index("listen 443")
    assert https < site().index("gzip off;") < site().index("location", https)
