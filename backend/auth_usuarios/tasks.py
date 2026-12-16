import logging
import smtplib
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from auth_usuarios.alerts import obtener_alertas_vencimiento
from auth_usuarios.models import Notificacion, UsuarioGesDoc
from auth_usuarios.notifications import crear_notificacion


logger = logging.getLogger(__name__)


@shared_task
def generar_alertas_vencimiento():
    creadas = 0
    for alerta in obtener_alertas_vencimiento():
        dias = alerta["dias_restantes"]
        umbral = next(dia for dia in (7, 15, 30) if dias <= dia)
        nombre = alerta["empleado"]
        contexto = f" de {nombre}" if nombre else ""
        cuando = "hoy" if dias == 0 else f"en {dias} días"
        titulo = f"{alerta['tipo']} próximo a vencer"
        mensaje = f"{alerta['titulo']}{contexto} vence {cuando} ({alerta['fecha']})."
        categoria = (
            Notificacion.Categoria.DOTACION
            if alerta["tipo"] == "Dotación"
            else Notificacion.Categoria.VENCIMIENTO
        )
        clave_evento = f"vencimiento:{alerta['clave']}:umbral:{umbral}"
        usuarios = UsuarioGesDoc.objects.filter(is_active=True).only(
            "id", "rol", "empleado_id"
        )
        for usuario in usuarios:
            rol = usuario.rol_efectivo
            if rol in {"ADMIN", "RRHH"}:
                url = alerta["url"]
            elif rol == "COLABORADOR" and alerta["empleado_id"] == usuario.empleado_id:
                url = "#dotacion" if alerta["tipo"] == "Dotación" else "#documentos"
            else:
                continue
            _, creada = crear_notificacion(
                usuario, clave_evento, categoria, titulo, mensaje, url
            )
            creadas += int(creada)
            if dias == 0:
                _, creada = crear_notificacion(
                    usuario,
                    f"vencimiento:{alerta['clave']}:fecha:0",
                    categoria,
                    f"Vence hoy: {alerta['titulo']}",
                    f"{alerta['titulo']}{contexto} vence hoy ({alerta['fecha']}).",
                    url,
                )
                creadas += int(creada)
    return creadas


@shared_task
def enviar_notificaciones_pendientes():
    if not settings.EMAIL_HOST or not settings.DEFAULT_FROM_EMAIL:
        logger.warning(
            "No se enviaron correos de GesDoc: configura EMAIL_HOST y DEFAULT_FROM_EMAIL."
        )
        return 0

    limite = timezone.now() - timedelta(days=30)
    pendientes = Notificacion.objects.filter(
        email_enviado_en__isnull=True,
        creado_en__gte=limite,
        usuario__is_active=True,
    ).exclude(usuario__email="").select_related("usuario").order_by("creado_en")[:100]
    enviados = 0
    for notificacion in pendientes:
        usuario = notificacion.usuario
        destino = usuario.email.strip()
        if not destino:
            continue
        url = settings.NOTIFICATION_APP_URL.rstrip("/") + "/" + notificacion.url
        cuerpo = (
            f"Hola {usuario.get_full_name() or usuario.username},\n\n"
            f"{notificacion.mensaje}\n\n"
            f"Consulta el aviso en GesDoc: {url}\n"
        )
        try:
            resultado = send_mail(
                notificacion.titulo,
                cuerpo,
                settings.DEFAULT_FROM_EMAIL,
                [destino],
                fail_silently=False,
            )
        except (OSError, smtplib.SMTPException, ValueError):
            logger.exception(
                "Falló el envío del correo para la notificación GesDoc %s.",
                notificacion.pk,
            )
            continue
        if resultado != 1:
            logger.error(
                "El backend de correo no aceptó la notificación GesDoc %s.",
                notificacion.pk,
            )
            continue
        notificacion.email_enviado_en = timezone.now()
        notificacion.save(update_fields=["email_enviado_en"])
        enviados += 1
    return enviados
