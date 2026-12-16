from rest_framework.viewsets import ModelViewSet
from .models import RegistroActividad


class AuditedModelViewSet(ModelViewSet):
    def _registrar(self, accion, instance):
        RegistroActividad.objects.create(
            usuario=self.request.user,
            accion=accion,
            entidad=instance._meta.label,
            registro_id=instance.pk,
            descripcion=f"{accion.title()} {instance._meta.verbose_name}",
        )

    def perform_create(self, serializer):
        instance = serializer.save()
        self._registrar(RegistroActividad.Accion.CREAR, instance)

    def perform_update(self, serializer):
        instance = serializer.save()
        self._registrar(RegistroActividad.Accion.ACTUALIZAR, instance)

    def perform_destroy(self, instance):
        self._registrar(RegistroActividad.Accion.ELIMINAR, instance)
        super().perform_destroy(instance)
