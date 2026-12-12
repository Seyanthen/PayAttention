from rest_framework.permissions import BasePermission


class IsOwner(BasePermission):
    """Allow access only when the requested object belongs to the user."""

    def has_object_permission(self, request, view, obj):
        # Viewsets also filter querysets by owner; this object-level check is
        # the defense-in-depth guard for detail routes.
        return getattr(obj, "owner_id", None) == request.user.id

