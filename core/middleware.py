"""The header shows each visitor's own name and cart count, so a page made for one visitor must
never be given to another."""

from django.utils.cache import patch_cache_control, patch_vary_headers


class PersonalPagesMiddleware:
    """Every HTML page sends Vary: Cookie, so a shared cache never mixes visitors. A signed-in
    visitor's pages also send Cache-Control: private, no-store, so none is kept at all, not even
    for the Back button after logging out on a shared computer. After AuthenticationMiddleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.get("Content-Type", "").startswith("text/html"):
            patch_vary_headers(response, ["Cookie"])
            if request.user.is_authenticated:
                patch_cache_control(response, private=True, no_store=True)
        return response
