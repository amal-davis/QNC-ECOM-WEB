"""Log in, register, log out and password reset (PRD pages 15 to 17, ACC-01 to ACC-03 and
ACC-06), on Django's auth views. docs/DESIGN.md §8.8.

Each form is one template part (templates/accounts/_*_form.html), used by the full page and
by the log in pop-up. A request with the header X-Auth-Dialog: 1 (static/js/account.js) gets
the part alone, marked X-Auth-Part: 1; a successful log in or register then answers JSON
{"ok": true, "redirect": <next or home>} instead of a redirect. Because the answer differs by
that header, every answer from these views sends Vary: X-Auth-Dialog and Cache-Control:
no-store, so no cache serves a part in place of a page or the other way round. Every page is
noindex.

`next` (INTEGRATION.md C11, ACC-02) goes through accounts.redirects: the whole same-site path
with its query string is kept, anything else falls back to the home page.
"""

from functools import wraps

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import views as auth
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.cache import add_never_cache_headers, patch_cache_control, patch_vary_headers
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from core.models import SiteSettings

from . import ratelimit
from .forms import LoginForm, NewPasswordForm, RegisterForm, ResetForm
from .redirects import next_or_home, safe_next

DIALOG_HEADER = "X-Auth-Dialog"
PART_HEADER = "X-Auth-Part"
DIALOG_IDS = "auth_%s"  # field ids in the pop-up, so they never match a page's own form


def in_dialog(request) -> bool:
    return request.headers.get(DIALOG_HEADER) == "1"


def auth_headers(view):
    """Vary: X-Auth-Dialog and Cache-Control: no-store on every answer (and never cached)."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        response = view(request, *args, **kwargs)
        add_never_cache_headers(response)
        patch_cache_control(response, no_store=True)
        patch_vary_headers(response, [DIALOG_HEADER])
        return response

    return wrapped


def part(request, template, context, status=200):
    """The form part alone, for the pop-up."""
    response = render(request, template, {**context, "in_dialog": True}, status=status)
    response[PART_HEADER] = "1"
    return response


def finished(request, url):
    """After logging in or registering: back to `url`, or JSON for the pop-up, which then
    reloads the page the visitor was on."""
    if in_dialog(request):
        return JsonResponse({"ok": True, "redirect": url})
    return redirect(url)


@method_decorator(auth_headers, name="dispatch")
class LoginView(auth.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True  # a logged-in visitor goes to next, or home

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and in_dialog(request):
            return finished(request, next_or_home(request))
        return super().dispatch(request, *args, **kwargs)

    def get_redirect_url(self):
        return safe_next(self.request)

    def get_success_url(self):
        return next_or_home(self.request)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if in_dialog(self.request):
            kwargs["auto_id"] = DIALOG_IDS
        return kwargs

    def get_template_names(self):
        if in_dialog(self.request):
            return ["accounts/_login_form.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["next"] = safe_next(self.request)
        context["in_dialog"] = in_dialog(self.request)
        return context

    def render_to_response(self, context, **kwargs):
        response = super().render_to_response(context, **kwargs)
        if in_dialog(self.request):
            response[PART_HEADER] = "1"
        return response

    def form_valid(self, form):
        response = super().form_valid(form)  # logs the user in
        if in_dialog(self.request):
            return finished(self.request, self.get_success_url())
        return response


@auth_headers
@sensitive_post_parameters("password")
@csrf_protect
def register(request):
    """/accounts/register/: creates the user and logs them in, then goes to next or home."""
    if request.user.is_authenticated:
        return finished(request, next_or_home(request))
    dialog = in_dialog(request)
    form = RegisterForm(
        request.POST or None, request=request, auto_id=DIALOG_IDS if dialog else "id_%s"
    )
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return finished(request, next_or_home(request))
    context = {"form": form, "next": safe_next(request)}
    if dialog:
        return part(request, "accounts/_register_form.html", context)
    return render(request, "accounts/register.html", context)


@require_POST
@csrf_protect
def logout_view(request):
    logout(request)
    messages.success(request, "You have logged out.")
    return redirect("home")


@login_required
@never_cache
def account(request):
    """/account/: the My account page comes in S3 (PRD page 18). Until then a placeholder,
    with Log out."""
    return render(request, "accounts/account.html")


def _reset_context():
    return {"business_name": SiteSettings.load().business_name or "QNC Interior"}


@method_decorator(auth_headers, name="dispatch")
class ResetView(auth.PasswordResetView):
    """The same "Check your email" whether or not the email has an account (ACC-03). Over the
    limit (ratelimit.RESET_EMAIL, RESET_IP) nothing is sent, and the answer is the same. In
    the pop-up, "Check your email" replaces the form there."""

    template_name = "accounts/password_reset.html"
    form_class = ResetForm
    email_template_name = "accounts/email/password_reset.txt"
    subject_template_name = "accounts/email/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if in_dialog(self.request):
            kwargs["auto_id"] = DIALOG_IDS
        return kwargs

    def get_template_names(self):
        if in_dialog(self.request):
            return ["accounts/_reset_form.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["next"] = safe_next(self.request)
        context["in_dialog"] = in_dialog(self.request)
        return context

    def render_to_response(self, context, **kwargs):
        response = super().render_to_response(context, **kwargs)
        if in_dialog(self.request):
            response[PART_HEADER] = "1"
        return response

    def sent(self):
        if in_dialog(self.request):
            return part(
                self.request, "accounts/_reset_sent.html", {"next": safe_next(self.request)}
            )
        return redirect(self.success_url)

    def form_valid(self, form):
        email = form.cleaned_data["email"]
        ip = ratelimit.client_ip(self.request)
        if ratelimit.blocked(ratelimit.RESET_EMAIL, email) or ratelimit.blocked(
            ratelimit.RESET_IP, ip
        ):
            return self.sent()
        ratelimit.hit(ratelimit.RESET_EMAIL, email)
        ratelimit.hit(ratelimit.RESET_IP, ip)
        form.save(
            use_https=self.request.is_secure(),
            token_generator=self.token_generator,
            from_email=self.from_email,
            email_template_name=self.email_template_name,
            subject_template_name=self.subject_template_name,
            request=self.request,
            html_email_template_name=self.html_email_template_name,
            extra_email_context=_reset_context(),
        )
        return self.sent()


@method_decorator(auth_headers, name="dispatch")
class ResetSentView(auth.PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


@method_decorator(auth_headers, name="dispatch")
class ResetConfirmView(auth.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    form_class = NewPasswordForm
    success_url = reverse_lazy("accounts:password_reset_complete")


@method_decorator(auth_headers, name="dispatch")
class ResetDoneView(auth.PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"
