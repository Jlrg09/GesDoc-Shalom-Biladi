from django.db import models


class Empresa(models.Model):
    nombre = models.CharField("Nombre", max_length=180)
    nit = models.CharField("NIT", max_length=30, unique=True, db_index=True)
    tipo = models.CharField("Tipo", max_length=80)
    persona_contacto = models.CharField("Persona de contacto", max_length=160, blank=True)
    telefono_contacto = models.CharField("Teléfono de contacto", max_length=40, blank=True)
    direccion_obra_principal = models.CharField("Dirección de obra principal", max_length=255, blank=True)
    activa = models.BooleanField("Activa", default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name_plural = "empresas"

    def __str__(self):
        return self.nombre
