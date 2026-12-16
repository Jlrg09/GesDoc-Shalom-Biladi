from django.db.models import Q
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.cache import patch_cache_control
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import permissions, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ReadOnlyModelViewSet
from auth_usuarios.audit import AuditedModelViewSet
from auth_usuarios.permissions import EsAdmin, EsAdminORRHH
from auth_usuarios.serializers import (
    NotificacionSerializer,
    RegistroActividadSerializer,
    UsuarioGesDocAdminSerializer,
)
from auth_usuarios.models import Notificacion, RegistroActividad, UsuarioGesDoc
from auth_usuarios.alerts import obtener_alertas_vencimiento
from empleados.models import Empleado


class MeView(APIView):
    def get(self, request):
        user = request.user
        employee = user.empleado
        return Response({
            "id": user.pk,
            "nombre": user.get_full_name() or user.username,
            "correo": user.email,
            "rol": user.rol_efectivo,
            "empleado_id": user.empleado_id,
            "empleado": ({
                "id": employee.pk,
                "nombres": employee.nombres,
                "apellidos": employee.apellidos,
                "cargo": employee.cargo,
                "empresa": employee.empresa_asignada.nombre,
                "talla_camisa": employee.talla_camisa,
                "talla_pantalon": employee.talla_pantalon,
            } if employee else None),
        })


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        response = Response({"csrfToken": get_token(request)})
        patch_cache_control(response, no_store=True, no_cache=True, must_revalidate=True)
        return response


class DashboardView(APIView):
    permission_classes = [EsAdminORRHH]

    def get(self, request):
        query = request.query_params.get("q", "").strip()
        resultados = []
        if query:
            resultados = [{
                "id": employee.id,
                "nombre": f"{employee.nombres} {employee.apellidos}",
                "documento": employee.numero_documento,
                "cargo": employee.cargo,
                "empresa": employee.empresa_asignada.nombre,
            } for employee in Empleado.objects.select_related("empresa_asignada").filter(
                Q(nombres__icontains=query) | Q(apellidos__icontains=query)
                | Q(numero_documento__icontains=query)
            )[:20]]
        return Response({
            "total_empleados": Empleado.objects.count(),
            "alertas": obtener_alertas_vencimiento(),
            "busqueda": resultados,
        })


class RegistroActividadViewSet(ReadOnlyModelViewSet):
    queryset = RegistroActividad.objects.select_related("usuario").all()
    serializer_class = RegistroActividadSerializer
    permission_classes = [EsAdmin]


class NotificacionViewSet(ReadOnlyModelViewSet):
    serializer_class = NotificacionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Notificacion.objects.filter(usuario=self.request.user)

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        return Response({
            "results": self.get_serializer(queryset[:50], many=True).data,
            "unread_count": queryset.filter(leida_en__isnull=True).count(),
        })

    @action(detail=True, methods=["post"], url_path="leer")
    def leer(self, request, pk=None):
        notificacion = self.get_object()
        if notificacion.leida_en is None:
            notificacion.leida_en = timezone.now()
            notificacion.save(update_fields=["leida_en"])
        return Response(self.get_serializer(notificacion).data)

    @action(detail=False, methods=["post"], url_path="leer-todas")
    def leer_todas(self, request):
        self.get_queryset().filter(leida_en__isnull=True).update(leida_en=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)


class UsuarioGesDocAdminViewSet(AuditedModelViewSet):
    serializer_class = UsuarioGesDocAdminSerializer
    permission_classes = [EsAdmin]

    def get_queryset(self):
        return UsuarioGesDoc.objects.select_related("empleado").order_by("username")

    def _has_other_active_admin(self, instance):
        admins = UsuarioGesDoc.objects.select_for_update().filter(
            is_active=True, rol__in=["ADMIN", "ADMINISTRADOR", "ADMINISTRATOR"]
        ).order_by("pk").values_list("pk", flat=True)
        return any(admin_id != instance.pk for admin_id in admins)

    def perform_update(self, serializer):
        instance = serializer.instance
        role = serializer.validated_data.get("rol", instance.rol)
        active = serializer.validated_data.get("is_active", instance.is_active)
        removing_admin = instance.is_active and instance.rol_efectivo == "ADMIN" and (
            role != UsuarioGesDoc.Rol.ADMIN or not active
        )
        with transaction.atomic():
            if removing_admin and not self._has_other_active_admin(instance):
                raise ValidationError(
                    "No se puede desactivar o cambiar el rol del último administrador activo."
                )
            super().perform_update(serializer)

    def perform_destroy(self, instance):
        if instance.pk == self.request.user.pk:
            raise ValidationError("No puedes eliminar tu propia cuenta de administrador.")
        try:
            with transaction.atomic():
                is_admin = instance.rol_efectivo == "ADMIN"
                remaining_admin = self._has_other_active_admin(instance)
                if instance.is_active and is_admin and not remaining_admin:
                    raise ValidationError("No se puede eliminar el último administrador activo.")
                super().perform_destroy(instance)
        except ProtectedError as error:
            raise ValidationError(
                "No se puede eliminar esta cuenta porque está vinculada a registros históricos. "
                "Desactívala para conservar la trazabilidad."
            ) from error
