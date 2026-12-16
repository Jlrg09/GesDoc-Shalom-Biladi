from rest_framework import serializers
from .models import EntregaDotacion, SolicitudDotacion


class EntregaDotacionSerializer(serializers.ModelSerializer):
    empleado_nombre = serializers.CharField(source="empleado", read_only=True)
    fecha_vencimiento = serializers.DateField(read_only=True)

    class Meta:
        model = EntregaDotacion
        fields = "__all__"
        read_only_fields = ["registrado_por", "creado_en"]


class SolicitudDotacionSerializer(serializers.ModelSerializer):
    empleado_nombre = serializers.CharField(source="empleado", read_only=True)

    class Meta:
        model = SolicitudDotacion
        fields = "__all__"
        read_only_fields = [
            "empleado", "estado", "solicitada_en", "aprobada_por", "revisada_en", "respuesta"
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.rol_efectivo in {"ADMIN", "RRHH"}:
            for field in ("estado", "respuesta"):
                self.fields[field].read_only = False

    def validate(self, attrs):
        tipo = attrs.get("tipo_solicitud", getattr(self.instance, "tipo_solicitud", None))
        talla_camisa = attrs.get(
            "talla_camisa_solicitada", getattr(self.instance, "talla_camisa_solicitada", "")
        )
        talla_pantalon = attrs.get(
            "talla_pantalon_solicitada", getattr(self.instance, "talla_pantalon_solicitada", "")
        )
        detalle = attrs.get("detalle", getattr(self.instance, "detalle", ""))
        estado = attrs.get("estado", getattr(self.instance, "estado", None))
        respuesta = attrs.get("respuesta", getattr(self.instance, "respuesta", ""))
        if tipo == SolicitudDotacion.Tipo.CAMBIO_TALLA and not (
            talla_camisa or talla_pantalon
        ):
            raise serializers.ValidationError("Indica al menos una talla nueva.")
        if tipo == SolicitudDotacion.Tipo.DOTACION and not detalle:
            raise serializers.ValidationError({"detalle": "Describe el elemento que necesitas."})
        if estado == SolicitudDotacion.Estado.RECHAZADA and not respuesta.strip():
            raise serializers.ValidationError({"respuesta": "Escribe una nota para rechazar la solicitud."})
        return attrs
