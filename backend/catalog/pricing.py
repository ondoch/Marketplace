from decimal import Decimal

from django.utils import timezone

from .models import Discount

CENT = Decimal("0.01")


def active_discounts(include_coupons=False):
    """Discounts that are live right now. Coupons are excluded unless asked for."""
    now = timezone.now()
    queryset = Discount.objects.filter(is_active=True, starts_at__lte=now, ends_at__gt=now)
    if not include_coupons:
        queryset = queryset.filter(coupon_code__isnull=True)
    return queryset


def get_pricing(product, discounts=None):
    """
    Returns (sale_price, base_price_or_None, discount_or_None).
    Considers automatic discounts only. The largest saving wins, and discounts don't stack.
    """
    base = Decimal(product.price)

    if discounts is None:
        discounts = active_discounts()

    best = None
    best_amount = Decimal("0")

    for discount in discounts:
        if not discount.applies_to(product):
            continue
        amount = discount.amount_off(base)
        if amount > best_amount:
            best, best_amount = discount, amount

    if best is None:
        return base, None, None

    return (base - best_amount).quantize(CENT), base, best


def best_price(product, automatic_discounts, coupon=None):
    """
    Returns (unit_price, coupon_used).
    The customer gets whichever is larger: the best automatic discount or the coupon.
    """
    base = Decimal(product.price)
    automatic_sale, _, _ = get_pricing(product, automatic_discounts)
    automatic_saving = base - automatic_sale

    if coupon is not None and coupon.applies_to(product):
        coupon_saving = coupon.amount_off(base)
        if coupon_saving > automatic_saving:
            return (base - coupon_saving).quantize(CENT), True

    return automatic_sale, False


def discount_label(discount):
    if discount is None:
        return ""
    if discount.kind == discount.Kind.PERCENT:
        return f"Save {int(discount.value)}%"
    return f"Save {discount.value:g} off"
