from datetime import timedelta

from django.contrib.auth import authenticate
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.utils import timezone
from rest_framework import generics, mixins, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from catalog.models import Category, Discount, Product, ProductImage, Review
from catalog.pricing import active_discounts
from orders.models import Order, OrderItem
from orders.services import OrderError, change_order_status

from .audit import AuditedMixin, record
from .models import AuditLog
from .permissions import IsManager, IsManagerOrReadOnly, is_manager
from .serializers import (
    AdminCategorySerializer,
    AdminDiscountSerializer,
    AdminOrderListSerializer,
    AdminOrderSerializer,
    AdminProductImageSerializer,
    AdminProductSerializer,
    AdminReviewSerializer,
    AuditLogSerializer,
    OrderStatusSerializer,
)

LOW_STOCK_LEVEL = 5


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        user = authenticate(
            request,
            username=(request.data.get("username") or "").strip(),
            password=request.data.get("password") or "",
        )
        if user is None or not user.is_active or not user.is_staff:
            return Response(
                {"detail": "Wrong username or password, or this account can't open the dashboard."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "username": user.get_username()})


class LogoutView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        request.auth.delete()  # invalidates this token on the server
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(
            {
                "username": request.user.get_username(),
                "is_manager": is_manager(request.user),
            }
        )


class OverviewView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        start_of_day = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)

        today_orders = Order.objects.filter(created_at__gte=start_of_day).exclude(
            status=Order.Status.CANCELLED
        )
        revenue = today_orders.aggregate(total=Sum("total"))["total"] or 0

        low_stock = Product.objects.filter(is_active=True, stock__lte=LOW_STOCK_LEVEL).order_by("stock")[:10]
        recent = Order.objects.order_by("-created_at")[:5]

        return Response(
            {
                "orders_today": today_orders.count(),
                "revenue_today": revenue,
                "pending_orders": Order.objects.filter(status=Order.Status.PENDING).count(),
                "live_discounts": active_discounts().count(),
                "low_stock": [{"id": p.id, "name": p.name, "stock": p.stock} for p in low_stock],
                "recent_orders": AdminOrderListSerializer(recent, many=True).data,
            }
        )


class AdminProductViewSet(AuditedMixin, viewsets.ModelViewSet):
    """Products are hidden rather than deleted, so order history stays intact."""

    permission_classes = [IsAdminUser, IsManagerOrReadOnly]
    serializer_class = AdminProductSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        queryset = (
            Product.objects.select_related("category")
            .prefetch_related("images")
            .order_by("-created_at")
        )
        q = self.request.query_params.get("q", "").strip()
        if q:
            queryset = queryset.filter(Q(name__icontains=q) | Q(slug__icontains=q))
        return queryset


class AdminProductImageViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminUser, IsManagerOrReadOnly]
    serializer_class = AdminProductImageSerializer
    queryset = ProductImage.objects.all()
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]


class AdminCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAdminUser]
    serializer_class = AdminCategorySerializer
    queryset = Category.objects.all()


class AdminDiscountViewSet(AuditedMixin, viewsets.ModelViewSet):
    """Automatic discounts and coupon codes are both managed here."""

    permission_classes = [IsAdminUser, IsManagerOrReadOnly]
    serializer_class = AdminDiscountSerializer
    queryset = Discount.objects.prefetch_related("products", "categories").order_by("-starts_at")


class AdminReviewViewSet(
    AuditedMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Any staff member can moderate reviews. Filter with ?status=pending or ?status=approved."""

    permission_classes = [IsAdminUser]
    serializer_class = AdminReviewSerializer
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = Review.objects.select_related("product").order_by("-created_at")
        review_status = self.request.query_params.get("status")
        if review_status == "pending":
            queryset = queryset.filter(is_approved=False)
        elif review_status == "approved":
            queryset = queryset.filter(is_approved=True)
        return queryset


class AdminOrderViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Orders are created only by the public checkout. Staff can view them and change status."""

    permission_classes = [IsAdminUser]
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        queryset = Order.objects.prefetch_related("items").order_by("-created_at")
        params = self.request.query_params

        order_status = params.get("status")
        if order_status:
            queryset = queryset.filter(status=order_status)

        q = params.get("q", "").strip()
        if q:
            queryset = queryset.filter(
                Q(reference__icontains=q) | Q(full_name__icontains=q) | Q(phone__icontains=q)
            )
        return queryset

    def get_serializer_class(self):
        if self.action == "retrieve":
            return AdminOrderSerializer
        return AdminOrderListSerializer

    def partial_update(self, request, *args, **kwargs):
        order = self.get_object()
        serializer = OrderStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        previous = order.status
        try:
            order = change_order_status(order, serializer.validated_data["status"])
        except OrderError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)

        if previous != order.status:
            record(request.user, "status", order, f"{previous} → {order.status}")

        return Response(AdminOrderSerializer(order).data)


class SalesReportView(APIView):
    """Managers only. Cancelled orders are excluded from revenue."""

    permission_classes = [IsAdminUser, IsManager]

    def get(self, request):
        try:
            days = int(request.query_params.get("days", 30))
        except ValueError:
            days = 30
        days = max(1, min(days, 365))
        since = timezone.now() - timedelta(days=days)

        paid = Order.objects.filter(created_at__gte=since).exclude(status=Order.Status.CANCELLED)
        totals = paid.aggregate(
            revenue=Sum("total"),
            orders=Count("id"),
            discounts=Sum("discount_total"),
        )
        order_count = totals["orders"] or 0
        revenue = totals["revenue"] or 0

        # Grouped in Python by local date, which behaves the same on SQLite and MySQL.
        daily = {}
        for created_at, total in paid.values_list("created_at", "total"):
            day = timezone.localtime(created_at).date().isoformat()
            row = daily.setdefault(day, {"date": day, "orders": 0, "revenue": 0.0})
            row["orders"] += 1
            row["revenue"] += float(total)

        line_total = ExpressionWrapper(
            F("price") * F("quantity"),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )
        top_products = (
            OrderItem.objects.filter(order__in=paid)
            .values("name")
            .annotate(units=Sum("quantity"), revenue=Sum(line_total))
            .order_by("-units")[:10]
        )

        statuses = (
            Order.objects.filter(created_at__gte=since)
            .values("status")
            .annotate(count=Count("id"))
        )

        return Response(
            {
                "days": days,
                "orders": order_count,
                "revenue": float(revenue),
                "discounts_given": float(totals["discounts"] or 0),
                "average_order": round(float(revenue) / order_count, 2) if order_count else 0,
                "daily": sorted(daily.values(), key=lambda row: row["date"]),
                "top_products": [
                    {"name": row["name"], "units": row["units"], "revenue": float(row["revenue"] or 0)}
                    for row in top_products
                ],
                "statuses": list(statuses),
            }
        )


class ActivityView(generics.ListAPIView):
    """The 100 most recent dashboard changes. Managers only."""

    permission_classes = [IsAdminUser, IsManager]
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        return AuditLog.objects.select_related("user").order_by("-created_at")[:100]
