from rest_framework import serializers
from auth_usuarios.fields import ProtectedFileModelSerializer
from .models import PlanillaSeguridadSocial


class PlanillaSerializer(ProtectedFileModelSerializer):
    protected_file_field = "comprobante_pdf"
    protected_file_route = "planilla-archivo"
    empleado_nombre = serializers.CharField(source="empleado", read_only=True)
    class Meta:
        model = PlanillaSeguridadSocial
        fields = "__all__"
        read_only_fields = ["subido_por"]

    def validate_mes(self, value):
        if not 1 <= value <= 12:
            raise serializers.ValidationError("El mes debe estar entre 1 y 12.")
        return value
