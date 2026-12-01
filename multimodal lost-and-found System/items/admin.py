from django.contrib import admin

from .models import Category, ItemReport, Location


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "is_active"]


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ["name", "is_active"]


@admin.register(ItemReport)
class ItemReportAdmin(admin.ModelAdmin):
    list_display = ["display_title", "item_type", "status", "reporter", "created_at"]
    list_filter = ["item_type", "status", "category"]
    search_fields = ["title", "description"]
