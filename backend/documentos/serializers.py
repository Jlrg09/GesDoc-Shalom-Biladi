from rest_framework import serializers
from auth_usuarios.fields import ProtectedFileModelSerializer
from .models import DocumentoEmpleado, DocumentoEmpresa


class DocumentoEmpleadoSerializer(ProtectedFileModelSerializer):
    protected_file_field = "archivo"
    protected_file_route = "documento-empleado-archivo"
    empleado_nombre = serializers.CharField(source="empleado", read_only=True)
    class Meta:
        model = DocumentoEmpleado
        fields = "__all__"
        read_only_fields = ["fecha_subida"]


class DocumentoEmpresaSerializer(ProtectedFileModelSerializer):
    protected_file_field = "archivo"
    protected_file_route = "documento-empresa-archivo"
    class Meta:
        model = DocumentoEmpresa
        fields = "__all__"
        read_only_fields = ["fecha_subida"]
