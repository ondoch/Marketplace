from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Order, OrderItem
from .services import restore_stock


class OrderAdminForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = "__all__"

    def clean_status(self):
        new_status = self.cleaned_data["status"]
        was_cancelled = bool(self.instance.pk) and self.instance.status == Order.Status.CANCELLED
        if was_cancelled and new_status != Order.Status.CANCELLED:
            raise ValidationError(
                "Cancelled orders can't be reopened. Ask the customer to place a new order."
            )
        return new_status


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    readonly_fields = ("product", "name", "price", "quantity")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    form = OrderAdminForm
    list_display = ("reference", "full_name", "phone", "city", "total", "status", "created_at")
    list_filter = ("status", "city", "created_at")
    search_fields = ("reference", "full_name", "phone", "email")
    list_editable = ("status",)
    readonly_fields = (
        "reference",
        "full_name",
        "phone",
        "email",
        "city",
        "address",
        "notes",
        "subtotal",
        "discount_total",
        "coupon_code",
        "shipping",
        "total",
        "created_at",
        "updated_at",
    )
    inlines = [OrderItemInline]

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        with transaction.atomic():
            became_cancelled = (
                change
                and "status" in form.changed_data
                and obj.status == Order.Status.CANCELLED
            )
            if became_cancelled:
                restore_stock(obj)
            super().save_model(request, obj, form, change)
