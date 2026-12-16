from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models


class PlanillaSeguridadSocial(models.Model):
    empleado = models.ForeignKey("empleados.Empleado", on_delete=models.CASCADE, related_name="planillas")
    anio = models.PositiveSmallIntegerField("Año")
    mes = models.PositiveSmallIntegerField("Mes")
    numero_planilla = models.CharField("Número de planilla", max_length=80)
    comprobante_pdf = models.FileField(
        "Comprobante PDF", upload_to="seguridad_social/%Y/%m/",
        validators=[FileExtensionValidator(allowed_extensions=["pdf"])],
    )
    fecha_pago = models.DateField("Fecha de pago")
    subido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="planillas_subidas"
    )

    class Meta:
        ordering = ["-anio", "-mes"]
        constraints = [
            models.UniqueConstraint(fields=["empleado", "anio", "mes"], name="uniq_planilla_empleado_periodo")
        ]
        indexes = [models.Index(fields=["anio", "mes"])]

    def __str__(self):
        return f"{self.empleado} - {self.mes:02}/{self.anio}"
