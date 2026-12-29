from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import models
from django.shortcuts import redirect
from django.urls import reverse
from django_celery_beat import admin as beat_admin
from django_celery_beat.models import (
    ClockedSchedule,
    CrontabSchedule,
    IntervalSchedule,
    PeriodicTask,
    SolarSchedule,
)
from unfold.admin import ModelAdmin
from unfold.widgets import (
    UnfoldAdminSelectWidget,
    UnfoldAdminTextareaWidget,
    UnfoldAdminTextInputWidget,
)

from core.models import SiteSettings


class SuperuserOnlyMixin:
    """Visible and editable by superusers only, whatever permissions a staff user has."""

    def _is_superuser(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_module_permission(self, request):
        return self._is_superuser(request)

    def has_view_permission(self, request, obj=None):
        return self._is_superuser(request)

    def has_add_permission(self, request, *args):
        return self._is_superuser(request)

    def has_change_permission(self, request, obj=None):
        return self._is_superuser(request)

    def has_delete_permission(self, request, obj=None):
        return self._is_superuser(request)


# Site settings


class EmailListField(forms.CharField):
    """A JSON list of email addresses, edited as one address per line."""

    widget = UnfoldAdminTextareaWidget(attrs={"rows": 3})

    def prepare_value(self, value):
        if isinstance(value, list):
            return "\n".join(value)
        return value

    def to_python(self, value):
        if isinstance(value, list):
            return value
        text = super().to_python(value)
        return [line.strip() for line in text.splitlines() if line.strip()]

    def validate(self, value):
        if self.required and not value:
            raise ValidationError(self.error_messages["required"], code="required")
        for email in value:
            try:
                validate_email(email)
            except ValidationError:
                raise ValidationError(
                    "“%(email)s” is not a valid email address.",
                    code="invalid",
                    params={"email": email},
                ) from None


def https_formfield(db_field, **kwargs):
    if isinstance(db_field, models.URLField):
        # A link typed without a scheme gets https://, as Django 6 will do by default.
        kwargs["assume_scheme"] = "https"
    return db_field.formfield(**kwargs)


class SiteSettingsForm(forms.ModelForm):
    order_alert_emails = EmailListField(
        required=False, help_text="Who gets order emails. One address per line."
    )
    enquiry_alert_emails = EmailListField(
        required=False, help_text="Who gets enquiry emails. One address per line."
    )
    careers_alert_emails = EmailListField(
        required=False, help_text="Who gets job application emails. One address per line."
    )

    class Meta:
        model = SiteSettings
        fields = (
            "business_name",
            "legal_name",
            "gstin",
            "address_line1",
            "address_line2",
            "city",
            "district",
            "pincode",
            "phone",
            "opening_hours",
            "whatsapp_number",
            "email",
            "google_maps_url",
            "map_embed_url",
            "office_address",
            "branches",
            "care_landline",
            "care_mobile",
            "care_email",
            "grievance_name",
            "grievance_designation",
            "grievance_landline",
            "grievance_mobile",
            "grievance_email",
            "delivery_info",
            "returns_info",
            "return_shipping",
            "ways_to_pay",
            "audit_date",
            "audit_signed_by",
            "facebook_url",
            "instagram_url",
            "youtube_url",
            "order_alert_emails",
            "enquiry_alert_emails",
            "careers_alert_emails",
            "delivery_hsn_code",
            "delivery_code_type",
            "delivery_gst_rate",
        )
        formfield_callback = https_formfield


@admin.register(SiteSettings)
class SiteSettingsAdmin(ModelAdmin):
    form = SiteSettingsForm
    fieldsets = (
        ("Business", {"fields": ("business_name", "legal_name", "gstin")}),
        (
            "Address",
            {"fields": ("address_line1", "address_line2", "city", "district", "pincode")},
        ),
        (
            "Contact",
            {
                "fields": (
                    "phone",
                    "opening_hours",
                    "whatsapp_number",
                    "email",
                    "google_maps_url",
                    "map_embed_url",
                )
            },
        ),
        (
            "Head office and branches",
            {
                "description": "Shown in the footer and on the Contact page.",
                "fields": ("office_address", "branches"),
            },
        ),
        (
            "Customer care",
            {
                "description": "Shown on the Contact page. The rules ask for all three.",
                "fields": ("care_landline", "care_mobile", "care_email"),
            },
        ),
        (
            "Grievance officer",
            {
                "description": "Shown on the Contact page, with a link in every page's footer. "
                "The rules ask for all five.",
                "fields": (
                    "grievance_name",
                    "grievance_designation",
                    "grievance_landline",
                    "grievance_mobile",
                    "grievance_email",
                ),
            },
        ),
        (
            "Delivery, returns and payment",
            {
                "description": "Shown on every product page. Plain text: leave an empty line "
                "between paragraphs. A blank box is hidden.",
                "fields": ("delivery_info", "returns_info", "return_shipping", "ways_to_pay"),
            },
        ),
        (
            "Dark patterns self-audit",
            {
                "description": "Shown on the certificate page.",
                "fields": ("audit_date", "audit_signed_by"),
            },
        ),
        ("Social media", {"fields": ("facebook_url", "instagram_url", "youtube_url")}),
        (
            "Alert emails",
            {"fields": ("order_alert_emails", "enquiry_alert_emails", "careers_alert_emails")},
        ),
        (
            "Delivery line tax",
            {
                "description": "Fill in all three, or leave all three blank until the CA "
                "confirms them.",
                "fields": ("delivery_hsn_code", "delivery_code_type", "delivery_gst_rate"),
            },
        ),
    )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if isinstance(db_field, models.URLField):
            kwargs["assume_scheme"] = "https"
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        """There is one row, so the list goes straight to it."""
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        row = SiteSettings.load()
        return redirect(reverse("admin:core_sitesettings_change", args=[row.pk]))


# Groups: superusers only, with Unfold styling.

admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(SuperuserOnlyMixin, BaseGroupAdmin, ModelAdmin):
    pass


# django-celery-beat: superusers only, with Unfold styling.

for model in (PeriodicTask, IntervalSchedule, CrontabSchedule, SolarSchedule, ClockedSchedule):
    admin.site.unregister(model)


class UnfoldTaskSelectWidget(UnfoldAdminSelectWidget, beat_admin.TaskSelectWidget):
    pass


class PeriodicTaskForm(beat_admin.PeriodicTaskForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["task"].widget = UnfoldAdminTextInputWidget()
        self.fields["regtask"].widget = UnfoldTaskSelectWidget()


@admin.register(PeriodicTask)
class PeriodicTaskAdmin(SuperuserOnlyMixin, beat_admin.PeriodicTaskAdmin, ModelAdmin):
    form = PeriodicTaskForm


@admin.register(IntervalSchedule)
class IntervalScheduleAdmin(SuperuserOnlyMixin, beat_admin.IntervalScheduleAdmin, ModelAdmin):
    pass


@admin.register(CrontabSchedule)
class CrontabScheduleAdmin(SuperuserOnlyMixin, beat_admin.CrontabScheduleAdmin, ModelAdmin):
    pass


@admin.register(SolarSchedule)
class SolarScheduleAdmin(SuperuserOnlyMixin, beat_admin.SolarScheduleAdmin, ModelAdmin):
    pass


@admin.register(ClockedSchedule)
class ClockedScheduleAdmin(SuperuserOnlyMixin, beat_admin.ClockedScheduleAdmin, ModelAdmin):
    pass
