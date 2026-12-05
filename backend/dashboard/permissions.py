from rest_framework.permissions import SAFE_METHODS, BasePermission

MANAGER_GROUP = "Manager"


def is_manager(user):
    """Superusers and members of the Manager group can change catalog data and see reports."""
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.groups.filter(name=MANAGER_GROUP).exists()


class IsManager(BasePermission):
    def has_permission(self, request, view):
        return is_manager(request.user)


class IsManagerOrReadOnly(BasePermission):
    """Any staff member can view. Only managers can change."""

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or is_manager(request.user)
