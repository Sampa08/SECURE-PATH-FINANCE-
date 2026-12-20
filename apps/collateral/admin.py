from django.contrib import admin
from .models import CollateralItem, CollateralInspection, CollateralRelease


@admin.register(CollateralItem)
class CollateralItemAdmin(admin.ModelAdmin):
    list_display = ("application", "category", "estimated_value_zmw", "submitted_at")
    list_filter = ("category",)


@admin.register(CollateralInspection)
class CollateralInspectionAdmin(admin.ModelAdmin):
    list_display = ("collateral", "inspector", "appraised_value_zmw", "condition", "custody_type")


@admin.register(CollateralRelease)
class CollateralReleaseAdmin(admin.ModelAdmin):
    list_display = ("collateral", "reason", "released_at", "released_by")
