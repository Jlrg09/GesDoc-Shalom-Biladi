from rest_framework import serializers
from .models import Empleado


class EmpleadoSerializer(serializers.ModelSerializer):
    empresa_nombre = serializers.CharField(source="empresa_asignada.nombre", read_only=True)
    rol_gesdoc = serializers.SerializerMethodField()

    class Meta:
        model = Empleado
        fields = "__all__"
        read_only_fields = ["fecha_creacion"]

    def get_rol_gesdoc(self, obj):
        users = getattr(obj, "usuarios_gesdoc_activos", None)
        if users is None:
            user = obj.usuarios_vinculados.filter(is_active=True).order_by("id").first()
        else:
            user = users[0] if users else None
        return user.rol_efectivo if user else ""
