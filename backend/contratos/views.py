from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from auth_usuarios.audit import AuditedModelViewSet
from auth_usuarios.file_security import private_file_response
from auth_usuarios.permissions import EsPropioOEquipo
from .models import Contrato
from .serializers import ContratoSerializer


class ContratoViewSet(AuditedModelViewSet):
    serializer_class = ContratoSerializer
    permission_classes = [EsPropioOEquipo]

    def get_queryset(self):
        queryset = Contrato.objects.select_related("empleado")
        if self.request.user.rol_efectivo == "COLABORADOR":
            return queryset.filter(empleado_id=self.request.user.empleado_id) if self.request.user.empleado_id else queryset.none()
        return queryset

    @action(detail=True, methods=["get"], url_path="archivo", url_name="archivo")
    def archivo_seguro(self, request, pk=None):
        contrato = self.get_object()
        if not contrato.archivo_contrato:
            raise NotFound("El archivo no está disponible.")
        return private_file_response(contrato.archivo_contrato)
