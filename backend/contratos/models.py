from django.db import models


class Contrato(models.Model):
    empleado = models.ForeignKey("empleados.Empleado", on_delete=models.CASCADE, related_name="contratos")
    tipo_contrato = models.CharField("Tipo de contrato", max_length=100)
    fecha_inicio = models.DateField("Fecha de inicio")
    fecha_fin = models.DateField("Fecha de finalización", null=True, blank=True, db_index=True)
    salario = models.DecimalField("Salario", max_digits=14, decimal_places=2)
    archivo_contrato = models.FileField("Archivo de contrato", upload_to="contratos/%Y/%m/")
    activo = models.BooleanField("Activo", default=True)
    observaciones = models.TextField("Observaciones", blank=True)

    class Meta:
        ordering = ["-fecha_inicio"]

    def __str__(self):
        return f"{self.tipo_contrato} - {self.empleado}"
