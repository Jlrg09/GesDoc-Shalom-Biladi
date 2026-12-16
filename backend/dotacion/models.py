from datetime import timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class EntregaDotacion(models.Model):
    class Estado(models.TextChoices):
        ENTREGADO = "ENTREGADO", "Entregado"
        ASIGNADO = "ASIGNADO", "Asignado"
        DEVUELTO = "DEVUELTO", "Devuelto"
        DADO_DE_BAJA = "DADO_DE_BAJA", "Dado de baja"

    empleado = models.ForeignKey("empleados.Empleado", on_delete=models.CASCADE, related_name="entregas_dotacion")
    fecha = models.DateField("Fecha de entrega")
    item = models.CharField("Ítem / descripción", max_length=180)
    cantidad = models.PositiveSmallIntegerField(
        "Cantidad", default=1, validators=[MinValueValidator(1)]
    )
    vigencia_dias = models.PositiveSmallIntegerField(
        "Vigencia sugerida en días",
        default=120,
        validators=[MinValueValidator(1), MaxValueValidator(3650)],
    )
    estado = models.CharField("Estado", max_length=20, choices=Estado.choices, default=Estado.ENTREGADO)
    talla_camisa = models.CharField("Talla de camisa", max_length=20, blank=True)
    talla_pantalon = models.CharField("Talla de pantalón", max_length=20, blank=True)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="entregas_dotacion_registradas"
    )
    observacion = models.TextField("Observación", blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha", "-id"]

    @property
    def fecha_vencimiento(self):
        return self.fecha + timedelta(days=self.vigencia_dias)

    def __str__(self):
        return f"{self.item} - {self.empleado}"


class SolicitudDotacion(models.Model):
    class Tipo(models.TextChoices):
        CAMBIO_TALLA = "CAMBIO_TALLA", "Cambio de talla"
        DOTACION = "DOTACION", "Dotación / reposición"

    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        APROBADA = "APROBADA", "Aprobada"
        RECHAZADA = "RECHAZADA", "Rechazada"

    empleado = models.ForeignKey("empleados.Empleado", on_delete=models.CASCADE, related_name="solicitudes_dotacion")
    tipo_solicitud = models.CharField("Tipo de solicitud", max_length=20, choices=Tipo.choices)
    talla_camisa_solicitada = models.CharField("Talla de camisa solicitada", max_length=20, blank=True)
    talla_pantalon_solicitada = models.CharField("Talla de pantalón solicitada", max_length=20, blank=True)
    detalle = models.CharField("Detalle de la solicitud", max_length=180, blank=True)
    observacion = models.TextField("Observación del colaborador", blank=True)
    estado = models.CharField("Estado", max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    solicitada_en = models.DateTimeField("Fecha de solicitud", auto_now_add=True)
    aprobada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="solicitudes_dotacion_revisadas",
    )
    revisada_en = models.DateTimeField("Fecha de revisión", null=True, blank=True)
    respuesta = models.TextField("Respuesta de RRHH", blank=True)

    class Meta:
        ordering = ["-solicitada_en"]

    def __str__(self):
        return f"{self.get_tipo_solicitud_display()} - {self.empleado}"
