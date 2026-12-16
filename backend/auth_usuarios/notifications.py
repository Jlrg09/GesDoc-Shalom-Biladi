from auth_usuarios.models import Notificacion, UsuarioGesDoc
from dotacion.models import SolicitudDotacion


def crear_notificacion(usuario, clave_evento, categoria, titulo, mensaje, url):
    return Notificacion.objects.get_or_create(
        usuario=usuario,
        clave_evento=clave_evento,
        defaults={
            "categoria": categoria,
            "titulo": titulo,
            "mensaje": mensaje,
            "url": url,
        },
    )


def _usuarios_gestion():
    return [
        usuario
        for usuario in UsuarioGesDoc.objects.filter(is_active=True).only("id", "rol")
        if usuario.rol_efectivo in {"ADMIN", "RRHH"}
    ]


def _nombre_empleado(empleado):
    return " ".join((empleado.nombres, empleado.apellidos)).strip()


def notificar_solicitud_creada(solicitud):
    empleado = solicitud.empleado
    nombre = _nombre_empleado(empleado)
    detalle = solicitud.detalle or solicitud.get_tipo_solicitud_display()
    mensaje = f"{nombre}: {detalle}"
    url = f"#persona/{empleado.pk}/dotacion"
    for usuario in _usuarios_gestion():
        crear_notificacion(
            usuario,
            f"solicitud:{solicitud.pk}:creada",
            Notificacion.Categoria.DOTACION,
            "Nueva solicitud de dotación",
            mensaje,
            url,
        )


def notificar_solicitud_resuelta(solicitud):
    empleado = solicitud.empleado
    titulo = (
        "Solicitud de dotación aprobada"
        if solicitud.estado == SolicitudDotacion.Estado.APROBADA
        else "Solicitud de dotación rechazada"
    )
    respuesta = solicitud.respuesta.strip()
    mensaje = respuesta or f"Tu solicitud de {solicitud.get_tipo_solicitud_display().lower()} fue revisada."
    for usuario in UsuarioGesDoc.objects.filter(
        is_active=True, empleado_id=empleado.pk
    ).only("id", "rol"):
        if usuario.rol_efectivo != "COLABORADOR":
            continue
        crear_notificacion(
            usuario,
            f"solicitud:{solicitud.pk}:resuelta:{solicitud.estado}",
            Notificacion.Categoria.DOTACION,
            titulo,
            mensaje,
            "#dotacion",
        )
