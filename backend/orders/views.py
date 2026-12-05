from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from .serializers import OrderCreateSerializer, OrderReceiptSerializer
from .services import OrderError, place_order


class OrderCreateView(generics.CreateAPIView):
    """Public checkout. The server prices, checks stock, applies coupons, and saves the order."""

    serializer_class = OrderCreateSerializer
    permission_classes = [AllowAny]
    authentication_classes = []  # anonymous checkout: no session or CSRF involved
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "orders"

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = dict(serializer.validated_data)
        items = data.pop("items")
        coupon_code = data.pop("couponCode", "")
        customer = data  # the remaining fields are the customer details

        try:
            order = place_order(customer, items, coupon_code)
        except OrderError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(OrderReceiptSerializer(order).data, status=status.HTTP_201_CREATED)
