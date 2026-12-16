from rest_framework import serializers
from .models import Notificacion, RegistroActividad, UsuarioGesDoc
from dotacion.models import SolicitudDotacion


class RegistroActividadSerializer(serializers.ModelSerializer):
    usuario_nombre = serializers.CharField(source="usuario.get_full_name", read_only=True)

    class Meta:
        model = RegistroActividad
        fields = ["id", "usuario_nombre", "accion", "entidad", "registro_id", "descripcion", "fecha"]


class NotificacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notificacion
        fields = ["id", "categoria", "titulo", "mensaje", "url", "creado_en", "leida_en"]


class RevisionSolicitudDotacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = SolicitudDotacion
        fields = "__all__"
        read_only_fields = [
            "empleado", "tipo_solicitud", "talla_camisa_solicitada", "talla_pantalon_solicitada",
            "detalle", "observacion", "solicitada_en", "aprobada_por", "revisada_en",
        ]


class UsuarioGesDocAdminSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True, allow_blank=False)
    external_id = serializers.CharField(required=True, max_length=160)

    class Meta:
        model = UsuarioGesDoc
        fields = [
            "id", "username", "email", "first_name", "last_name", "external_id",
            "rol", "empleado", "is_active", "date_joined",
        ]
        read_only_fields = ["id", "date_joined"]

    def validate_email(self, value):
        normalized = value.strip().lower()
        queryset = UsuarioGesDoc.objects.filter(email__iexact=normalized)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("Ya existe una cuenta con ese correo.")
        return normalized

    def validate_external_id(self, value):
        normalized = value.strip()
        if self.instance and normalized != self.instance.external_id:
            raise serializers.ValidationError("El identificador SSO no se puede cambiar desde GesDoc.")
        queryset = UsuarioGesDoc.objects.filter(external_id=normalized)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("Ya existe una cuenta con ese identificador SSO.")
        return normalized

    def validate(self, attrs):
        role = attrs.get("rol", getattr(self.instance, "rol", None))
        employee = attrs.get("empleado", getattr(self.instance, "empleado", None))
        if role == UsuarioGesDoc.Rol.COLABORADOR and employee is None:
            raise serializers.ValidationError({
                "empleado": "Asocia una ficha de empleado para asignar el rol Colaborador."
            })

        if self.instance:
            active = attrs.get("is_active", self.instance.is_active)
            actor = self.context["request"].user
            if self.instance.pk == actor.pk and (role != UsuarioGesDoc.Rol.ADMIN or not active):
                raise serializers.ValidationError(
                    "No puedes cambiar tu propio rol de administrador ni desactivar tu cuenta."
                )
            removing_admin = self.instance.rol_efectivo == "ADMIN" and (
                role != UsuarioGesDoc.Rol.ADMIN or not active
            )
            if removing_admin and not UsuarioGesDoc.objects.filter(
                is_active=True, rol__in=["ADMIN", "ADMINISTRADOR", "ADMINISTRATOR"]
            ).exclude(pk=self.instance.pk).exists():
                raise serializers.ValidationError(
                    "No se puede desactivar o cambiar el rol del último administrador activo."
                )
        return attrs

    def create(self, validated_data):
        user = UsuarioGesDoc(**validated_data)
        user.set_unusable_password()
        user.save()
        return user

