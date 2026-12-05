from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("admin/products", views.AdminProductViewSet, basename="admin-products")
router.register("admin/product-images", views.AdminProductImageViewSet, basename="admin-product-images")
router.register("admin/categories", views.AdminCategoryViewSet, basename="admin-categories")
router.register("admin/discounts", views.AdminDiscountViewSet, basename="admin-discounts")
router.register("admin/orders", views.AdminOrderViewSet, basename="admin-orders")
router.register("admin/reviews", views.AdminReviewViewSet, basename="admin-reviews")

urlpatterns = [
    path("auth/login/", views.LoginView.as_view(), name="admin-login"),
    path("auth/logout/", views.LogoutView.as_view(), name="admin-logout"),
    path("auth/me/", views.MeView.as_view(), name="admin-me"),
    path("admin/overview/", views.OverviewView.as_view(), name="admin-overview"),
    path("admin/reports/sales/", views.SalesReportView.as_view(), name="admin-report-sales"),
    path("admin/activity/", views.ActivityView.as_view(), name="admin-activity"),
] + router.urls
