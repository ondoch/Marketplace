from django.utils import timezone
from django.utils.text import slugify
from rest_framework import serializers

from catalog.models import Category, Discount, Product, ProductImage, Review
from orders.models import Order, OrderItem

from .models import AuditLog


def unique_slug(name):
    base = slugify(name)[:150] or "product"
    slug, n = base, 2
    while Product.objects.filter(slug=slug).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


class AdminCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "position"]


class AdminProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "product", "image", "image_url", "position"]


class AdminProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    images = AdminProductImageSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "category",
            "category_name",
            "description",
            "price",
            "stock",
            "badge",
            "is_active",
            "is_new",
            "is_best_seller",
            "images",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {"slug": {"required": False}}

    def create(self, validated_data):
        if not validated_data.get("slug"):
            validated_data["slug"] = unique_slug(validated_data["name"])
        return super().create(validated_data)


class AdminDiscountSerializer(serializers.ModelSerializer):
    products = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Product.objects.all(), required=False
    )
    categories = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Category.objects.all(), required=False
    )
    status = serializers.SerializerMethodField()

    class Meta:
        model = Discount
        fields = [
            "id",
            "name",
            "kind",
            "value",
            "scope",
            "products",
            "categories",
            "starts_at",
            "ends_at",
            "is_active",
            "status",
            "coupon_code",
            "max_uses",
            "uses",
        ]

    def get_status(self, obj):
        now = timezone.now()
        if not obj.is_active:
            return "off"
        if now < obj.starts_at:
            return "scheduled"
        if now >= obj.ends_at:
            return "expired"
        return "live"

    def validate_coupon_code(self, value):
        value = (value or "").strip().upper()
        return value or None

    def validate(self, attrs):
        instance = self.instance

        def current(field):
            if field in attrs:
                return attrs[field]
            return getattr(instance, field, None)

        kind = current("kind")
        value = current("value")
        starts = current("starts_at")
        ends = current("ends_at")
        scope = current("scope")

        errors = {}
        if starts and ends and ends <= starts:
            errors["ends_at"] = "The end date must be after the start date."
        if value is not None:
            if kind == Discount.Kind.PERCENT and not (0 < value <= 100):
                errors["value"] = "A percent discount must be between 0 and 100."
            if kind == Discount.Kind.FIXED and value <= 0:
                errors["value"] = "A fixed amount must be greater than 0."
        if scope == Discount.Scope.PRODUCT and "products" in attrs and not attrs["products"]:
            errors["products"] = "Choose at least one product for this discount."
        if scope == Discount.Scope.CATEGORY and "categories" in attrs and not attrs["categories"]:
            errors["categories"] = "Choose at least one category for this discount."

        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class AdminOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ["name", "price", "quantity"]


class AdminOrderListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ["id", "reference", "full_name", "phone", "city", "total", "status", "created_at"]


class AdminOrderSerializer(serializers.ModelSerializer):
    items = AdminOrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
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
            "status",
            "created_at",
            "items",
        ]


class OrderStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices)


class AdminReviewSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id",
            "product",
            "product_name",
            "author",
            "rating",
            "comment",
            "is_approved",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "product",
            "product_name",
            "author",
            "rating",
            "comment",
            "created_at",
        ]


class AuditLogSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = ["id", "user", "action", "model", "object_id", "summary", "created_at"]

    def get_user(self, obj):
        return obj.user.get_username() if obj.user else "System"
