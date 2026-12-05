from rest_framework import serializers

from .models import Order
from .services import MAX_QUANTITY


class OrderItemInputSerializer(serializers.Serializer):
    productId = serializers.CharField(max_length=160)
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_QUANTITY)


class OrderCreateSerializer(serializers.Serializer):
    fullName = serializers.CharField(max_length=100)
    phone = serializers.RegexField(
        r"^\+?[0-9\s-]{9,15}$",
        max_length=20,
        error_messages={"invalid": "Enter a valid phone number."},
    )
    email = serializers.EmailField(required=False, allow_blank=True, max_length=254)
    city = serializers.CharField(max_length=100)
    address = serializers.CharField(max_length=255)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=1000)
    couponCode = serializers.CharField(required=False, allow_blank=True, max_length=30)
    items = OrderItemInputSerializer(many=True, allow_empty=False)


class OrderReceiptSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = [
            "reference",
            "subtotal",
            "discount_total",
            "shipping",
            "total",
            "status",
            "coupon_code",
        ]
