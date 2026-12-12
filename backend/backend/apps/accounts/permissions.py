from rest_framework.permissions import BasePermission
from .roles import ROLE_PERMISSIONS

class PortalPermission(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user.is_authenticated and user.is_active and user.has_perm("accounts." + ROLE_PERMISSIONS[view.role]))
