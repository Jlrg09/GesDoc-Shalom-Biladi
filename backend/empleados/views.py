from django.contrib.auth import get_user_model
from django.db.models import Prefetch
from auth_usuarios.audit import AuditedModelViewSet
from auth_usuarios.permissions import EsPropioOEquipo
from .models import Empleado
from .serializers import EmpleadoSerializer


class EmpleadoViewSet(AuditedModelViewSet):
    serializer_class = EmpleadoSerializer
    permission_classes = [EsPropioOEquipo]

    def get_queryset(self):
        active_users = get_user_model().objects.filter(is_active=True).only(
            "id", "rol", "empleado_id"
        ).order_by("id")
        queryset = Empleado.objects.select_related("empresa_asignada").prefetch_related(
            Prefetch("usuarios_vinculados", queryset=active_users, to_attr="usuarios_gesdoc_activos")
        )
        if self.request.user.rol_efectivo == "COLABORADOR":
            return queryset.filter(id=self.request.user.empleado_id) if self.request.user.empleado_id else queryset.none()
        return queryset
