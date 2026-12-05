from .models import AuditLog


def snapshot(obj, fields):
    """Current values of the given fields as text, for comparing before and after a save."""
    values = {}
    for field in fields:
        value = getattr(obj, field, None)
        if hasattr(value, "all"):  # many-to-many managers are not compared
            continue
        values[field] = "" if value is None else str(value)
    return values


def record(user, action, obj, summary=""):
    AuditLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action=action,
        model=obj.__class__.__name__,
        object_id=str(obj.pk),
        summary=(summary or str(obj))[:255],
    )


class AuditedMixin:
    """Writes an audit entry for every create, update and delete made through the dashboard."""

    def perform_create(self, serializer):
        obj = serializer.save()
        record(self.request.user, "create", obj)

    def perform_update(self, serializer):
        fields = list(serializer.validated_data.keys())
        before = snapshot(serializer.instance, fields)
        obj = serializer.save()
        after = snapshot(obj, fields)

        changes = [
            f"{field}: {before[field]} → {after.get(field, '')}"
            for field in fields
            if field in before and before[field] != after.get(field)
        ]
        record(self.request.user, "update", obj, "; ".join(changes) or "Saved, no field changes")

    def perform_destroy(self, instance):
        record(self.request.user, "delete", instance)
        instance.delete()
