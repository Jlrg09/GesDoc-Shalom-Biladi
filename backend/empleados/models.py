from django.db import models


class Empleado(models.Model):
    class Estado(models.TextChoices):
        ACTIVO = "ACTIVO", "Activo"
        INACTIVO = "INACTIVO", "Inactivo"
        RETIRADO = "RETIRADO", "Retirado"

    empresa_asignada = models.ForeignKey(
        "empresas.Empresa", on_delete=models.PROTECT, related_name="empleados"
    )
    tipo_documento = models.CharField("Tipo de documento", max_length=20)
    numero_documento = models.CharField("Número de documento", max_length=40, unique=True, db_index=True)
    nombres = models.CharField("Nombres", max_length=120)
    apellidos = models.CharField("Apellidos", max_length=120)
    cargo = models.CharField("Cargo", max_length=120, blank=True)
    telefono = models.CharField("Teléfono", max_length=40, blank=True)
    contacto_emergencia_nombre = models.CharField("Contacto de emergencia", max_length=160, blank=True)
    contacto_emergencia_telefono = models.CharField("Teléfono de emergencia", max_length=40, blank=True)
    talla_camisa = models.CharField("Talla de camisa", max_length=20, blank=True)
    talla_pantalon = models.CharField("Talla de pantalón", max_length=20, blank=True)
    estado = models.CharField("Estado", max_length=20, choices=Estado.choices, default=Estado.ACTIVO)
    fecha_creacion = models.DateTimeField("Fecha de creación", auto_now_add=True)

    class Meta:
        ordering = ["apellidos", "nombres"]

    def __str__(self):
        return f"{self.nombres} {self.apellidos} ({self.numero_documento})"
