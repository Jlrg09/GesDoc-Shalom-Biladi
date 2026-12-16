from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from auth_usuarios.audit import AuditedModelViewSet
from auth_usuarios.file_security import private_file_response
from auth_usuarios.permissions import EsPropioOEquipo
from .models import PlanillaSeguridadSocial
from .serializers import PlanillaSerializer


class PlanillaViewSet(AuditedModelViewSet):
    serializer_class = PlanillaSerializer
    permission_classes = [EsPropioOEquipo]

    def get_queryset(self):
        queryset = PlanillaSeguridadSocial.objects.select_related("empleado", "subido_por")
        if self.request.user.rol_efectivo == "COLABORADOR":
            return queryset.filter(empleado_id=self.request.user.empleado_id) if self.request.user.empleado_id else queryset.none()
        return queryset

    def perform_create(self, serializer):
        instance = serializer.save(subido_por=self.request.user)
        self._registrar("CREAR", instance)

    @action(detail=True, methods=["get"], url_path="archivo", url_name="archivo")
    def archivo_seguro(self, request, pk=None):
        planilla = self.get_object()
        if not planilla.comprobante_pdf:
            raise NotFound("El comprobante no está disponible.")
        return private_file_response(planilla.comprobante_pdf)
