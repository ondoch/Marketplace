from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    image = models.ImageField(upload_to="categories/", blank=True)
    image_url = models.URLField(
        blank=True,
        help_text="External image link. Used when no image is uploaded.",
    )
    position = models.PositiveSmallIntegerField(default=0, help_text="Lower numbers show first.")

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    description = models.TextField(blank=True)
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Base price. Discounts are applied separately.",
    )
    stock = models.PositiveIntegerField(default=0)
    badge = models.CharField(max_length=20, blank=True, help_text='Optional label such as "Sale".')
    is_active = models.BooleanField(default=True, help_text="Hidden from the shop when unchecked.")
    is_new = models.BooleanField(default=False)
    is_best_seller = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class ProductImage(models.Model):
    product = models.ForeignKey(Product, related_name="images", on_delete=models.CASCADE)
    image = models.ImageField(upload_to="products/", blank=True)
    image_url = models.URLField(
        blank=True,
        help_text="External image link. Used when no image is uploaded.",
    )
    position = models.PositiveSmallIntegerField(
        default=0,
        help_text="Lower numbers show first. The position 0 image is used on product cards.",
    )

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.product.name} image {self.position}"


class Review(models.Model):
    product = models.ForeignKey(Product, related_name="reviews", on_delete=models.CASCADE)
    author = models.CharField(max_length=100)
    rating = models.PositiveSmallIntegerField(choices=[(n, str(n)) for n in range(1, 6)])
    comment = models.TextField()
    is_approved = models.BooleanField(default=False, help_text="Only approved reviews show in the shop.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.product.name} by {self.author} ({self.rating}/5)"


class Discount(models.Model):
    class Kind(models.TextChoices):
        PERCENT = "percent", "Percent off"
        FIXED = "fixed", "Fixed amount off"

    class Scope(models.TextChoices):
        PRODUCT = "product", "Specific products"
        CATEGORY = "category", "A category"
        ALL = "all", "Whole shop"

    name = models.CharField(max_length=100, help_text='Shown to staff, for example "Weekend sale".')
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.PERCENT)
    value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="For percent: 1 to 100. For fixed: the amount off.",
    )
    scope = models.CharField(max_length=10, choices=Scope.choices, default=Scope.PRODUCT)
    products = models.ManyToManyField(Product, blank=True, related_name="discounts")
    categories = models.ManyToManyField(Category, blank=True, related_name="discounts")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # Coupons: leave the code empty for an automatic discount.
    coupon_code = models.CharField(
        max_length=30,
        unique=True,
        null=True,
        blank=True,
        help_text="Leave empty for an automatic discount. Customers type this code at checkout.",
    )
    max_uses = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Leave empty for unlimited uses.",
    )
    uses = models.PositiveIntegerField(default=0, editable=False)

    class Meta:
        ordering = ["-starts_at"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        # Codes are stored in upper case. An empty code is stored as NULL,
        # so the unique constraint applies only to real codes.
        code = (self.coupon_code or "").strip().upper()
        self.coupon_code = code or None
        super().save(*args, **kwargs)

    def clean(self):
        if self.ends_at and self.starts_at and self.ends_at <= self.starts_at:
            raise ValidationError("The end date must be after the start date.")
        if self.kind == self.Kind.PERCENT and not (0 < self.value <= 100):
            raise ValidationError({"value": "A percent discount must be between 0 and 100."})
        if self.kind == self.Kind.FIXED and self.value <= 0:
            raise ValidationError({"value": "A fixed discount must be greater than 0."})

    def applies_to(self, product):
        if self.scope == self.Scope.ALL:
            return True
        if self.scope == self.Scope.CATEGORY:
            return self.categories.filter(pk=product.category_id).exists()
        return self.products.filter(pk=product.pk).exists()

    def amount_off(self, price):
        if self.kind == self.Kind.PERCENT:
            return (price * self.value / Decimal("100")).quantize(Decimal("0.01"))
        return min(self.value, price)
