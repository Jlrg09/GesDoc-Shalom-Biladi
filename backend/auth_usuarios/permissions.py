from rest_framework.permissions import BasePermission, SAFE_METHODS


class EsAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.rol_efectivo == "ADMIN")


class EsAdminORRHH(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated
            and request.user.rol_efectivo in {"ADMIN", "RRHH"}
        )


class EsPropioOEquipo(BasePermission):
    """RRHH/Admin operan sobre el equipo; colaboradores solo leen su propio recurso."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.rol_efectivo in {"ADMIN", "RRHH"}:
            return True
        return user.rol_efectivo == "COLABORADOR" and request.method in SAFE_METHODS

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.rol_efectivo in {"ADMIN", "RRHH"}:
            return True
        empleado = getattr(obj, "empleado", None)
        if empleado is None:
            empleado = obj if hasattr(obj, "usuarios_vinculados") else None
        return bool(user.rol_efectivo == "COLABORADOR" and request.method in SAFE_METHODS
                    and user.empleado_id and getattr(empleado, "id", None) == user.empleado_id)


class PuedeSolicitarDotacion(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.rol_efectivo in {"ADMIN", "RRHH"}:
            return True
        return user.rol_efectivo == "COLABORADOR" and (
            request.method in SAFE_METHODS or request.method == "POST"
        )

    def has_object_permission(self, request, view, obj):
        user = request.user
        return bool(
            user.rol_efectivo in {"ADMIN", "RRHH"}
            or (user.rol_efectivo == "COLABORADOR" and request.method in SAFE_METHODS
                and user.empleado_id == obj.empleado_id)
        )
