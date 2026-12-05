import uuid
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from catalog.models import Discount, Product
from catalog.pricing import active_discounts, best_price

from .models import Order, OrderItem

FREE_SHIPPING_THRESHOLD = Decimal("50.00")
SHIPPING_FEE = Decimal("6.50")
MAX_QUANTITY = 10
CENT = Decimal("0.01")


class OrderError(Exception):
    """A problem the customer can fix. The message is shown to them as written."""


def shipping_for(subtotal):
    return Decimal("0.00") if subtotal >= FREE_SHIPPING_THRESHOLD else SHIPPING_FEE


def _new_reference():
    return "NYB-" + uuid.uuid4().hex[:8].upper()


def find_coupon(code):
    """Returns a valid coupon, or None when no code was given. Locks the row until the order ends."""
    code = (code or "").strip().upper()
    if not code:
        return None

    now = timezone.now()
    coupon = (
        Discount.objects.select_for_update()
        .filter(coupon_code=code, is_active=True, starts_at__lte=now, ends_at__gt=now)
        .first()
    )
    if coupon is None:
        raise OrderError("That discount code isn't valid right now.")
    if coupon.max_uses is not None and coupon.uses >= coupon.max_uses:
        raise OrderError("That discount code has been fully used.")
    return coupon


@transaction.atomic
def place_order(customer, cart_lines, coupon_code=""):
    """
    customer: dict with fullName, phone, email, city, address, notes
    cart_lines: list of dicts with productId (product slug) and quantity
    coupon_code: optional code typed at checkout

    Prices, discounts and shipping are calculated here. Nothing financial is taken from the request.
    """
    quantities = {}
    for line in cart_lines:
        slug = line["productId"]
        quantities[slug] = quantities.get(slug, 0) + line["quantity"]

    products = {
        p.slug: p
        for p in Product.objects.select_for_update().filter(
            slug__in=list(quantities.keys()),
            is_active=True,
        )
    }
    if len(products) != len(quantities):
        raise OrderError("Some items in your cart are no longer available. Please review your cart.")

    coupon = find_coupon(coupon_code)
    automatic = list(active_discounts())

    priced_lines = []
    subtotal = Decimal("0.00")
    discount_total = Decimal("0.00")
    coupon_applied = False

    for slug, quantity in quantities.items():
        product = products[slug]

        if quantity < 1 or quantity > MAX_QUANTITY:
            raise OrderError(f'You can order between 1 and {MAX_QUANTITY} of "{product.name}".')
        if product.stock < quantity:
            raise OrderError(
                f'Only {product.stock} of "{product.name}" left in stock. Please update your cart.'
            )

        base = Decimal(product.price)
        unit_price, used = best_price(product, automatic, coupon)
        coupon_applied = coupon_applied or used

        subtotal += unit_price * quantity
        discount_total += (base - unit_price) * quantity
        priced_lines.append((product, quantity, unit_price))

    if coupon is not None and not coupon_applied:
        raise OrderError(
            "This code doesn't apply to anything in your cart, "
            "or your items already have a better discount."
        )

    shipping = shipping_for(subtotal)

    order = Order.objects.create(
        reference=_new_reference(),
        full_name=customer["fullName"],
        phone=customer["phone"],
        email=customer.get("email", ""),
        city=customer["city"],
        address=customer["address"],
        notes=customer.get("notes", ""),
        subtotal=subtotal,
        discount_total=discount_total.quantize(CENT),
        shipping=shipping,
        total=subtotal + shipping,
        coupon_code=coupon.coupon_code if coupon_applied else "",
    )

    if coupon_applied:
        # One use per order, counted inside the same transaction.
        Discount.objects.filter(pk=coupon.pk).update(uses=F("uses") + 1)

    for product, quantity, unit_price in priced_lines:
        OrderItem.objects.create(
            order=order,
            product=product,
            name=product.name,
            price=unit_price,
            quantity=quantity,
        )
        Product.objects.filter(pk=product.pk).update(stock=F("stock") - quantity)

    return order


def restore_stock(order):
    """Puts a cancelled order's items back in stock. Call once, when cancelling."""
    for item in order.items.all():
        if item.product_id:
            Product.objects.filter(pk=item.product_id).update(stock=F("stock") + item.quantity)


@transaction.atomic
def change_order_status(order, new_status):
    """Cancelling returns stock exactly once. Cancelled orders can't be reopened."""
    order = Order.objects.select_for_update().get(pk=order.pk)

    if order.status == Order.Status.CANCELLED and new_status != Order.Status.CANCELLED:
        raise OrderError("Cancelled orders can't be reopened. Ask the customer to place a new order.")

    if new_status == Order.Status.CANCELLED and order.status != Order.Status.CANCELLED:
        restore_stock(order)

    order.status = new_status
    order.save(update_fields=["status", "updated_at"])
    return order
