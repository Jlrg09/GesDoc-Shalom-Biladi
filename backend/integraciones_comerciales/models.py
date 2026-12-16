from django.conf import settings
from django.db import models


class ContenidoComercialTraducible(models.Model):
    class EstadoTraduccion(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        PROCESANDO = "PROCESANDO", "Procesando"
        COMPLETADO = "COMPLETADO", "Completado"
        ERROR = "ERROR", "Error"

    estado_traduccion = models.CharField(
        max_length=12,
        choices=EstadoTraduccion.choices,
        default=EstadoTraduccion.COMPLETADO,
    )
    idioma_base = models.CharField(max_length=12, default="es")
    idiomas_destino = models.JSONField(default=list)
    traducido_automaticamente = models.BooleanField(default=False)
    campos_traducidos_automaticamente = models.JSONField(default=dict)
    error_traduccion = models.CharField(max_length=255, blank=True)

    class Meta:
        abstract = True


class VacanteComercial(ContenidoComercialTraducible):
    class Area(models.TextChoices):
        ACABADOS = "Acabados", "Acabados"
        ELECTRICAS = "Eléctricas", "Eléctricas"
        LIMPIEZA = "Limpieza", "Limpieza"

    class Estado(models.TextChoices):
        ABIERTA = "open", "Abierta"
        CERRADA = "closed", "Cerrada"

    area = models.CharField(max_length=40, choices=Area.choices)
    location = models.CharField(max_length=255)
    title = models.JSONField(default=dict)
    requirements = models.JSONField(default=dict)
    contract_type = models.JSONField(default=dict)
    status = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.ABIERTA, db_index=True
    )
    api_source_id = models.PositiveBigIntegerField(null=True, blank=True, unique=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="vacantes_comerciales_creadas",
    )
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="vacantes_comerciales_actualizadas",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return str(self.title.get(self.idioma_base, self.area))


class ProyectoComercial(ContenidoComercialTraducible):
    class Categoria(models.TextChoices):
        DRYWALL = "Drywall", "Drywall"
        PINTURA = "Pintura", "Pintura"
        ELECTRICAS = "Eléctricas", "Eléctricas"
        LIMPIEZA = "Limpieza", "Limpieza"

    class Estado(models.TextChoices):
        EN_EJECUCION = "En ejecución", "En ejecución"
        FINALIZADA = "Finalizada", "Finalizada"

    class Visibilidad(models.TextChoices):
        PUBLICADO = "published", "Publicado"
        ARCHIVADO = "archived", "Archivado"

    category = models.CharField(max_length=40, choices=Categoria.choices)
    status = models.CharField(max_length=30, choices=Estado.choices)
    location = models.CharField(max_length=255)
    area = models.JSONField(default=dict)
    norm = models.JSONField(default=dict)
    year = models.PositiveSmallIntegerField()
    title = models.JSONField(default=dict)
    short = models.JSONField(default=dict)
    scope = models.JSONField(default=dict)
    visibility = models.CharField(
        max_length=12,
        choices=Visibilidad.choices,
        default=Visibilidad.PUBLICADO,
        db_index=True,
    )
    api_source_id = models.PositiveBigIntegerField(null=True, blank=True, unique=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="proyectos_comerciales_creados",
    )
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="proyectos_comerciales_actualizados",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "-created_at", "-id"]

    def __str__(self):
        return str(self.title.get(self.idioma_base, self.category))
