from django.db.models import Q
from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import Category, Product
from .pricing import active_discounts, get_pricing
from .serializers import CategorySerializer, ProductDetailSerializer, ProductSerializer


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    lookup_field = "slug"
    permission_classes = [AllowAny]


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Public catalog. Only active products are returned.

    List query parameters:
      ?category=<category-slug>
      ?q=<search text>
      ?new=1
      ?bestsellers=1
      ?discounted=1
    """

    lookup_field = "slug"
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = (
            Product.objects.filter(is_active=True)
            .select_related("category")
            .prefetch_related("images")
        )
        params = self.request.query_params

        category = params.get("category")
        if category:
            queryset = queryset.filter(category__slug=category)

        search = params.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(category__name__icontains=search)
            )

        if params.get("new") == "1":
            queryset = queryset.filter(is_new=True)

        if params.get("bestsellers") == "1":
            queryset = queryset.filter(is_best_seller=True)

        return queryset

    def list(self, request, *args, **kwargs):
        products = self.filter_queryset(self.get_queryset())

        if request.query_params.get("discounted") == "1":
            discounts = list(active_discounts())
            products = [p for p in products if get_pricing(p, discounts)[1] is not None]

        serializer = self.get_serializer(products, many=True)
        return Response(serializer.data)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        # Loaded once per request and shared by every product serializer.
        context["discounts"] = list(active_discounts())
        return context

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ProductDetailSerializer
        return ProductSerializer
