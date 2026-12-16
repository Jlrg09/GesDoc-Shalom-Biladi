from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from auth_usuarios.audit import AuditedModelViewSet
from auth_usuarios.file_security import private_file_response
from auth_usuarios.permissions import EsAdminORRHH, EsPropioOEquipo
from .models import DocumentoEmpleado, DocumentoEmpresa
from .serializers import DocumentoEmpleadoSerializer, DocumentoEmpresaSerializer


class DocumentoEmpleadoViewSet(AuditedModelViewSet):
    serializer_class = DocumentoEmpleadoSerializer
    permission_classes = [EsPropioOEquipo]

    def get_queryset(self):
        queryset = DocumentoEmpleado.objects.select_related("empleado")
        if self.request.user.rol_efectivo == "COLABORADOR":
            return queryset.filter(empleado_id=self.request.user.empleado_id) if self.request.user.empleado_id else queryset.none()
        return queryset

    @action(detail=True, methods=["get"], url_path="archivo", url_name="archivo")
    def archivo_seguro(self, request, pk=None):
        documento = self.get_object()
        if not documento.archivo:
            raise NotFound("El archivo no está disponible.")
        return private_file_response(documento.archivo)


class DocumentoEmpresaViewSet(AuditedModelViewSet):
    queryset = DocumentoEmpresa.objects.all()
    serializer_class = DocumentoEmpresaSerializer
    permission_classes = [EsAdminORRHH]

    @action(detail=True, methods=["get"], url_path="archivo", url_name="archivo")
    def archivo_seguro(self, request, pk=None):
        documento = self.get_object()
        if not documento.archivo:
            raise NotFound("El archivo no está disponible.")
        return private_file_response(documento.archivo)
