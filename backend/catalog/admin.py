from django.contrib import admin
from django.utils import timezone

from .models import Category, Discount, Product, ProductImage, Review

admin.site.site_header = "Nyaboke admin"
admin.site.site_title = "Nyaboke admin"
admin.site.index_title = "Manage your shop"


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "position")
    list_editable = ("position",)
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ("image", "image_url", "position")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "price", "stock", "is_active", "is_new", "is_best_seller")
    list_editable = ("price", "stock", "is_active", "is_new", "is_best_seller")
    list_filter = ("is_active", "is_new", "is_best_seller", "category")
    search_fields = ("name", "slug", "category__name")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [ProductImageInline]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "author", "rating", "is_approved", "created_at")
    list_editable = ("is_approved",)
    list_filter = ("is_approved", "rating")
    search_fields = ("product__name", "author", "comment")


@admin.register(Discount)
class DiscountAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "value", "scope", "coupon_code", "starts_at", "ends_at", "is_active", "status")
    list_editable = ("is_active",)
    list_filter = ("is_active", "kind", "scope")
    search_fields = ("name", "coupon_code")
    filter_horizontal = ("products", "categories")
    readonly_fields = ("uses",)
    fieldsets = (
        (None, {"fields": ("name", "is_active")}),
        ("Discount", {"fields": ("kind", "value")}),
        ("Applies to", {"fields": ("scope", "products", "categories")}),
        ("When", {"fields": ("starts_at", "ends_at")}),
        ("Coupon code (optional)", {"fields": ("coupon_code", "max_uses", "uses")}),
    )

    @admin.display(description="Status")
    def status(self, obj):
        now = timezone.now()
        if not obj.is_active:
            return "Off"
        if now < obj.starts_at:
            return "Scheduled"
        if now >= obj.ends_at:
            return "Expired"
        return "Live"
