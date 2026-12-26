from django.contrib import admin

from brand_api.models import Brand, BrandMembership


class MembershipInline(admin.TabularInline):
    model = BrandMembership
    fields = ("user", "role")
    autocomplete_fields = ("user",)
    extra = 0


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ("name", "timezone", "country", "is_active")
    search_fields = ("name", "slug")
    fields = ("name", "slug", "timezone", "country", "accent_color",
              "is_active")
    readonly_fields = ("slug",)
    inlines = [MembershipInline]

    def has_delete_permission(self, request, obj=None):
        return False  # deactivate instead, so history is kept
