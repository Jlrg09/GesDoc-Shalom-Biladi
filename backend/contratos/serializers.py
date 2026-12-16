from rest_framework import serializers
from auth_usuarios.fields import ProtectedFileModelSerializer
from .models import Contrato


class ContratoSerializer(ProtectedFileModelSerializer):
    protected_file_field = "archivo_contrato"
    protected_file_route = "contrato-archivo"
    empleado_nombre = serializers.CharField(source="empleado", read_only=True)

    class Meta:
        model = Contrato
        fields = "__all__"
