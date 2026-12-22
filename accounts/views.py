"""Log in, register, log out and password reset (PRD pages 15 to 17, ACC-01 to ACC-03 and
ACC-06), on Django's auth views. docs/DESIGN.md §8.8. Every page is noindex and never cached.

`next` (INTEGRATION.md C11, ACC-02) goes through accounts.redirects: the whole same-site path
with its query string is kept, anything else falls back to the home page.
"""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import views as auth
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from core.models import SiteSettings

from . import ratelimit
from .forms import LoginForm, NewPasswordForm, RegisterForm, ResetForm
from .redirects import next_or_home, safe_next


class LoginView(auth.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True  # a logged-in visitor goes to next, or home

    def get_redirect_url(self):
        return safe_next(self.request)

    def get_success_url(self):
        return next_or_home(self.request)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["next"] = safe_next(self.request)
        return context


@sensitive_post_parameters("password")
@csrf_protect
@never_cache
def register(request):
    """/accounts/register/: creates the user and logs them in, then goes to next or home."""
    if request.user.is_authenticated:
        return redirect(next_or_home(request))
    form = RegisterForm(request.POST or None, request=request)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect(next_or_home(request))
    return render(request, "accounts/register.html", {"form": form, "next": safe_next(request)})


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


@method_decorator(never_cache, name="dispatch")
class ResetView(auth.PasswordResetView):
    """The same "check your email" page whether or not the email has an account (ACC-03).
    Over the limit (ratelimit.RESET_EMAIL, RESET_IP) nothing is sent, and the page is the
    same."""

    template_name = "accounts/password_reset.html"
    form_class = ResetForm
    email_template_name = "accounts/email/password_reset.txt"
    subject_template_name = "accounts/email/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    def form_valid_send(self, form):
        form.save(
            domain_override=None,
            subject_template_name=self.subject_template_name,
            email_template_name=self.email_template_name,
            use_https=self.request.is_secure(),
            token_generator=self.token_generator,
            from_email=self.from_email,
            request=self.request,
            html_email_template_name=self.html_email_template_name,
            extra_email_context=_reset_context(),
        )
        return redirect(self.success_url)

    def form_valid(self, form):
        email = form.cleaned_data["email"]
        ip = ratelimit.client_ip(self.request)
        if ratelimit.blocked(ratelimit.RESET_EMAIL, email) or ratelimit.blocked(
            ratelimit.RESET_IP, ip
        ):
            return redirect(self.success_url)
        ratelimit.hit(ratelimit.RESET_EMAIL, email)
        ratelimit.hit(ratelimit.RESET_IP, ip)
        return self.form_valid_send(form)


@method_decorator(never_cache, name="dispatch")
class ResetSentView(auth.PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class ResetConfirmView(auth.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    form_class = NewPasswordForm
    success_url = reverse_lazy("accounts:password_reset_complete")


@method_decorator(never_cache, name="dispatch")
class ResetDoneView(auth.PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"
