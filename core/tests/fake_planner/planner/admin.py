from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import Design


@admin.register(Design)
class DesignAdmin(ModelAdmin):
    pass
