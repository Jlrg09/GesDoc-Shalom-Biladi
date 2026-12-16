from django.db import models


class DocumentoEmpleado(models.Model):
    empleado = models.ForeignKey("empleados.Empleado", on_delete=models.CASCADE, related_name="documentos")
    tipo_documento = models.CharField("Tipo de documento", max_length=80)
    titulo = models.CharField("Título", max_length=180)
    archivo = models.FileField("Archivo", upload_to="empleados/documentos/%Y/%m/")
    fecha_subida = models.DateTimeField("Fecha de subida", auto_now_add=True)
    fecha_vencimiento = models.DateField("Fecha de vencimiento", null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-fecha_subida"]

    def __str__(self):
        return self.titulo


class DocumentoEmpresa(models.Model):
    categoria = models.CharField("Categoría", max_length=100)
    titulo = models.CharField("Título", max_length=180)
    descripcion = models.TextField("Descripción", blank=True)
    archivo = models.FileField("Archivo", upload_to="empresas/documentos/%Y/%m/")
    fecha_subida = models.DateTimeField("Fecha de subida", auto_now_add=True)
    fecha_vencimiento = models.DateField("Fecha de vencimiento", null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-fecha_subida"]

    def __str__(self):
        return self.titulo
