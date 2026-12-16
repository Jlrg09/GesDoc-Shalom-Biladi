from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class UsuarioGesDoc(AbstractUser):
    class Rol(models.TextChoices):
        ADMIN = "ADMIN", "Administrador"
        RRHH = "RRHH", "Recursos Humanos"
        COLABORADOR = "COLABORADOR", "Colaborador"

    external_id = models.CharField("Identificador SSO", max_length=160, unique=True)
    rol = models.CharField("Rol", max_length=20, choices=Rol.choices)
    empleado = models.ForeignKey(
        "empleados.Empleado", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="usuarios_vinculados",
    )

    @property
    def rol_efectivo(self):
        aliases = {
            "ADMINISTRADOR": "ADMIN",
            "ADMINISTRATOR": "ADMIN",
            "HEADHUNTER": "RRHH",
            "HEAD_HUNTER": "RRHH",
            "RECURSOS": "RRHH",
            "RECURSOS_HUMANOS": "RRHH",
            "GERENTE": "RRHH",
            "MANAGER": "RRHH",
            "EMPLOYEE": "COLABORADOR",
        }
        return aliases.get(self.rol.upper(), self.rol.upper())

    def __str__(self):
        return self.get_full_name() or self.username


class RegistroActividad(models.Model):
    class Accion(models.TextChoices):
        CREAR = "CREAR", "Crear"
        ACTUALIZAR = "ACTUALIZAR", "Actualizar"
        ELIMINAR = "ELIMINAR", "Eliminar"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="actividades"
    )
    accion = models.CharField(max_length=20, choices=Accion.choices)
    entidad = models.CharField(max_length=120)
    registro_id = models.CharField(max_length=80)
    descripcion = models.CharField(max_length=255)
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.accion} {self.entidad} #{self.registro_id}"


class Notificacion(models.Model):
    class Categoria(models.TextChoices):
        VENCIMIENTO = "VENCIMIENTO", "Vencimiento"
        DOTACION = "DOTACION", "Dotación"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notificaciones"
    )
    clave_evento = models.CharField(max_length=180)
    categoria = models.CharField(max_length=20, choices=Categoria.choices)
    titulo = models.CharField(max_length=180)
    mensaje = models.CharField(max_length=500)
    url = models.CharField(max_length=255, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)
    leida_en = models.DateTimeField(null=True, blank=True)
    email_enviado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creado_en", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "clave_evento"],
                name="uniq_notificacion_usuario_evento",
            )
        ]
        indexes = [models.Index(fields=["usuario", "leida_en"])]

    def __str__(self):
        return f"{self.titulo} - {self.usuario}"
