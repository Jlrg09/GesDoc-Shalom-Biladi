from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from auth_usuarios.permissions import EsPropioOEquipo, PuedeSolicitarDotacion
from auth_usuarios.audit import AuditedModelViewSet
from auth_usuarios.notifications import (
    notificar_solicitud_creada,
    notificar_solicitud_resuelta,
)
from .models import EntregaDotacion, SolicitudDotacion
from .serializers import EntregaDotacionSerializer, SolicitudDotacionSerializer


class EntregaDotacionViewSet(AuditedModelViewSet):
    serializer_class = EntregaDotacionSerializer
    permission_classes = [EsPropioOEquipo]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = EntregaDotacion.objects.select_related("empleado", "registrado_por")
        if self.request.user.rol_efectivo == "COLABORADOR":
            return queryset.filter(empleado_id=self.request.user.empleado_id) if self.request.user.empleado_id else queryset.none()
        return queryset

    def perform_create(self, serializer):
        if self.request.user.rol_efectivo == "COLABORADOR":
            raise PermissionDenied("El colaborador no puede registrar entregas.")
        instance = serializer.save(registrado_por=self.request.user)
        self._registrar("CREAR", instance)


class SolicitudDotacionViewSet(AuditedModelViewSet):
    serializer_class = SolicitudDotacionSerializer
    permission_classes = [PuedeSolicitarDotacion]

    def get_queryset(self):
        queryset = SolicitudDotacion.objects.select_related("empleado", "aprobada_por")
        if self.request.user.rol_efectivo == "COLABORADOR":
            return queryset.filter(empleado_id=self.request.user.empleado_id) if self.request.user.empleado_id else queryset.none()
        return queryset

    def perform_create(self, serializer):
        if self.request.user.rol_efectivo == "COLABORADOR":
            if not self.request.user.empleado_id:
                raise PermissionDenied("La cuenta no tiene un empleado vinculado.")
            instance = serializer.save(empleado_id=self.request.user.empleado_id)
        else:
            instance = serializer.save()
        self._registrar("CREAR", instance)
        notificar_solicitud_creada(instance)

    def update(self, request, *args, **kwargs):
        if request.user.rol_efectivo == "COLABORADOR":
            raise PermissionDenied("Solo RRHH o ADMIN pueden revisar solicitudes.")
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        estado = serializer.validated_data.get("estado")
        if estado not in {SolicitudDotacion.Estado.APROBADA, SolicitudDotacion.Estado.RECHAZADA}:
            raise PermissionDenied("La revisión debe quedar aprobada o rechazada.")
        estado_anterior = serializer.instance.estado
        with transaction.atomic():
            solicitud = serializer.save(aprobada_por=self.request.user, revisada_en=timezone.now())
            if estado_anterior == SolicitudDotacion.Estado.PENDIENTE:
                notificar_solicitud_resuelta(solicitud)
            if estado == SolicitudDotacion.Estado.APROBADA and solicitud.tipo_solicitud == SolicitudDotacion.Tipo.CAMBIO_TALLA:
                empleado = solicitud.empleado
                campos_actualizados = []
                if solicitud.talla_camisa_solicitada:
                    empleado.talla_camisa = solicitud.talla_camisa_solicitada
                    campos_actualizados.append("talla_camisa")
                if solicitud.talla_pantalon_solicitada:
                    empleado.talla_pantalon = solicitud.talla_pantalon_solicitada
                    campos_actualizados.append("talla_pantalon")
                if campos_actualizados:
                    empleado.save(update_fields=campos_actualizados)
            self._registrar("ACTUALIZAR", solicitud)
