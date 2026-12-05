from django.db.models import Avg
from rest_framework import serializers

from .models import Category, Product, Review
from .pricing import discount_label, get_pricing


def absolute_url(file_field, fallback_url, request):
    """The uploaded file if one exists, otherwise the external URL."""
    if file_field:
        return request.build_absolute_uri(file_field.url) if request else file_field.url
    return fallback_url or ""


class CategorySerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ["name", "slug", "image"]

    def get_image(self, obj):
        return absolute_url(obj.image, obj.image_url, self.context.get("request"))


class ReviewSerializer(serializers.ModelSerializer):
    id = serializers.SerializerMethodField()
    productId = serializers.SerializerMethodField()
    date = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ["id", "productId", "author", "rating", "date", "comment"]

    def get_id(self, obj):
        return str(obj.pk)

    def get_productId(self, obj):
        return obj.product.slug

    def get_date(self, obj):
        return obj.created_at.date().isoformat()


class ProductSerializer(serializers.ModelSerializer):
    id = serializers.SerializerMethodField()
    category = serializers.CharField(source="category.name")
    price = serializers.SerializerMethodField()
    oldprice = serializers.SerializerMethodField()
    discountLabel = serializers.SerializerMethodField()
    image = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    isNew = serializers.BooleanField(source="is_new")
    isBestSeller = serializers.BooleanField(source="is_best_seller")
    rating = serializers.SerializerMethodField()
    reviews = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "category",
            "description",
            "price",
            "oldprice",
            "discountLabel",
            "image",
            "images",
            "badge",
            "isNew",
            "isBestSeller",
            "rating",
            "reviews",
            "stock",
        ]

    def _pricing(self, obj):
        # Cached per product so price, oldprice and label share one calculation.
        cache = self.context.setdefault("_pricing_cache", {})
        if obj.pk not in cache:
            cache[obj.pk] = get_pricing(obj, self.context.get("discounts"))
        return cache[obj.pk]

    def get_id(self, obj):
        # The slug is the public ID, so URLs read /products/botanical-face-serum
        return obj.slug

    def get_price(self, obj):
        sale_price, _, _ = self._pricing(obj)
        return sale_price

    def get_oldprice(self, obj):
        _, base, _ = self._pricing(obj)
        return base  # None unless a discount applies

    def get_discountLabel(self, obj):
        _, _, discount = self._pricing(obj)
        return discount_label(discount)

    def get_images(self, obj):
        request = self.context.get("request")
        return [absolute_url(image.image, image.image_url, request) for image in obj.images.all()]

    def get_image(self, obj):
        images = self.get_images(obj)
        return images[0] if images else ""

    def get_rating(self, obj):
        average = obj.reviews.filter(is_approved=True).aggregate(avg=Avg("rating"))["avg"]
        return round(average, 1) if average else 0

    def get_reviews(self, obj):
        return obj.reviews.filter(is_approved=True).count()


class ProductDetailSerializer(ProductSerializer):
    reviewList = serializers.SerializerMethodField()

    class Meta(ProductSerializer.Meta):
        fields = ProductSerializer.Meta.fields + ["reviewList"]

    def get_reviewList(self, obj):
        reviews = obj.reviews.filter(is_approved=True).order_by("-created_at")
        return ReviewSerializer(reviews, many=True, context=self.context).data
