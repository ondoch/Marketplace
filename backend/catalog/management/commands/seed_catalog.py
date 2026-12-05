from datetime import datetime

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from catalog.models import Category, Product, ProductImage, Review


def photo(photo_id, width=900):
    return f"https://images.unsplash.com/{photo_id}?auto=format&fit=crop&w={width}&q=85"


# (name, slug, photo id)
CATEGORIES = [
    ("Men's Fashion", "mens-fashion", "photo-1598033129183-c4f50c736f10"),
    ("Women's Fashion", "womens-fashion", "photo-1590874103328-eac38a683ce7"),
    ("Footwear", "footwear", "photo-1542291026-7eec264c27ff"),
    ("Watches", "watches", "photo-1524805444758-089113d48a6d"),
    ("Bags", "bags", "photo-1553062407-98eeb64c6a62"),
    ("Accessories", "accessories", "photo-1511499767150-a48a237f0083"),
    ("Home & Living", "home-living", "photo-1600210492486-724fe5c67fb0"),
    ("Beauty & Care", "beauty-care", "photo-1608248543803-ba4f8c70ae0b"),
]

# (slug, name, category name, price, photo id, is_new, is_best_seller)
PRODUCTS = [
    ("everyday-canvas-backpack", "Everyday Canvas Backpack", "Bags", 59, "photo-1553062407-98eeb64c6a62", False, True),
    ("minimal-leather-sneakers", "Minimal Leather Sneakers", "Footwear", 59, "photo-1542291026-7eec264c27ff", True, False),
    ("classic-heritage-watch", "Classic Heritage Watch", "Watches", 129, "photo-1524805444758-089113d48a6d", True, True),
    ("modern-tortoise-sunglasses", "Modern Tortoise Sunglasses", "Accessories", 49, "photo-1511499767150-a48a237f0083", False, True),
    ("botanical-face-serum", "Botanical Face Serum", "Beauty & Care", 24, "photo-1608248543803-ba4f8c70ae0b", False, False),
    ("relaxed-cotton-overshirt", "Relaxed Cotton Overshirt", "Men's Fashion", 68, "photo-1598033129183-c4f50c736f10", True, False),
    ("structured-everyday-tote", "Structured Everyday Tote", "Women's Fashion", 89, "photo-1590874103328-eac38a683ce7", False, True),
    ("soft-knit-throw-blanket", "Soft Knit Throw Blanket", "Home & Living", 54, "photo-1600210492486-724fe5c67fb0", True, False),
    ("trail-bottle-olive", "Trail Bottle - Olive", "Accessories", 32, "photo-1602143407151-7111542de6e8", False, False),
    ("essential-leather-wallet", "Essential Leather Wallet", "Accessories", 39, "photo-1627123424574-724758594e93", False, True),
]

# slug -> [(author, rating, date, comment)]
REVIEWS = {
    "everyday-canvas-backpack": [
        ("Amina K.", 5, "2026-09-12", "Sturdy, roomy, and the canvas feels great. Perfect for daily commuting."),
        ("Brian O.", 4, "2026-08-30", "Good quality for the price. The zip could be a little smoother."),
    ],
    "minimal-leather-sneakers": [
        ("Grace W.", 5, "2026-10-02", "Very comfortable and goes with everything. Fits true to size."),
        ("Dennis M.", 4, "2026-09-18", "Clean minimal design. Took a day or two to break in."),
    ],
    "classic-heritage-watch": [
        ("Sarah N.", 5, "2026-10-21", "Gorgeous watch with a classic look. Gets compliments all the time."),
        ("Peter L.", 5, "2026-09-05", "Excellent build and the strap is very comfortable."),
    ],
    "modern-tortoise-sunglasses": [
        ("Joy A.", 4, "2026-08-14", "Stylish frames and good UV protection. Light on the face."),
        ("Kevin R.", 5, "2026-10-09", "The tortoise color is richer in person. Love them."),
    ],
    "botanical-face-serum": [
        ("Mercy T.", 5, "2026-10-15", "My skin feels softer after two weeks. Absorbs quickly."),
        ("Lydia O.", 4, "2026-09-27", "Light, pleasant scent. Would like a larger bottle size."),
    ],
    "relaxed-cotton-overshirt": [
        ("Samuel G.", 4, "2026-09-22", "Nice weight and a relaxed fit. Good for layering."),
        ("Paul M.", 5, "2026-10-04", "Soft cotton and well stitched. Will buy another color."),
    ],
    "structured-everyday-tote": [
        ("Winnie C.", 5, "2026-10-11", "Fits my laptop and essentials easily. Strong handles."),
        ("Esther J.", 4, "2026-08-25", "Beautiful structure. A bit heavy when fully loaded."),
    ],
    "soft-knit-throw-blanket": [
        ("Frank D.", 5, "2026-09-30", "Super cosy on cold evenings. The knit is very even."),
        ("Ruth B.", 4, "2026-10-18", "Soft and warm. Shedding is minimal after a few washes."),
    ],
    "trail-bottle-olive": [
        ("Tom K.", 4, "2026-09-08", "Keeps water cold for hours. The olive color is lovely."),
        ("Anne W.", 5, "2026-10-26", "Leak-free and easy to clean. Great for the gym."),
    ],
    "essential-leather-wallet": [
        ("Collins M.", 5, "2026-10-01", "Solid leather and slim enough for my pocket."),
        ("Janet A.", 5, "2026-09-14", "Quality is top notch. Feels like it will last years."),
    ],
}


class Command(BaseCommand):
    help = "Load the starter catalog. Runs only when the product table is empty."

    @transaction.atomic
    def handle(self, *args, **options):
        if Product.objects.exists():
            self.stdout.write("Products already exist. Nothing was changed.")
            return

        categories = {}
        for position, (name, slug, photo_id) in enumerate(CATEGORIES):
            category, _ = Category.objects.get_or_create(
                slug=slug,
                defaults={"name": name, "image_url": photo(photo_id, 400), "position": position},
            )
            categories[name] = category

        for slug, name, category_name, price, photo_id, is_new, is_best in PRODUCTS:
            product = Product.objects.create(
                slug=slug,
                name=name,
                category=categories[category_name],
                price=price,
                stock=25,
                is_new=is_new,
                is_best_seller=is_best,
            )
            ProductImage.objects.create(product=product, image_url=photo(photo_id), position=0)

            for author, rating, date, comment in REVIEWS.get(slug, []):
                review = Review.objects.create(
                    product=product,
                    author=author,
                    rating=rating,
                    comment=comment,
                    is_approved=True,
                )
                # created_at is set automatically on create, so correct it afterwards.
                Review.objects.filter(pk=review.pk).update(
                    created_at=timezone.make_aware(datetime.fromisoformat(date))
                )

        self.stdout.write(
            self.style.SUCCESS(f"Loaded {len(PRODUCTS)} products with categories and reviews.")
        )
