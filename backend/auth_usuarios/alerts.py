from datetime import timedelta
from django.utils import timezone
from contratos.models import Contrato
from documentos.models import DocumentoEmpleado, DocumentoEmpresa
from dotacion.models import EntregaDotacion


def obtener_alertas_vencimiento(hoy=None):
    hoy = hoy or timezone.localdate()
    limite = hoy + timedelta(days=30)
    contratos = Contrato.objects.filter(
        activo=True, fecha_fin__gte=hoy, fecha_fin__lte=limite
    ).select_related("empleado")
    documentos = DocumentoEmpleado.objects.filter(
        fecha_vencimiento__gte=hoy, fecha_vencimiento__lte=limite
    ).select_related("empleado")
    documentos_empresa = DocumentoEmpresa.objects.filter(
        fecha_vencimiento__gte=hoy, fecha_vencimiento__lte=limite
    )
    entregas = EntregaDotacion.objects.filter(
        estado__in=[EntregaDotacion.Estado.ENTREGADO, EntregaDotacion.Estado.ASIGNADO]
    ).select_related("empleado")
    alertas = []
    for tipo, registros, campo_fecha, url_tab in (
        ("Contrato", contratos, "fecha_fin", "contractuales"),
        ("Documento", documentos, "fecha_vencimiento", "afiliaciones"),
    ):
        for registro in registros:
            fecha = getattr(registro, campo_fecha)
            dias = (fecha - hoy).days
            empleado = registro.empleado
            nombre_empleado = " ".join((empleado.nombres, empleado.apellidos)).strip()
            if tipo == "Documento":
                tipo_documento = registro.tipo_documento.lower()
                url_tab = (
                    "afiliaciones"
                    if any(
                        termino in tipo_documento
                        for termino in ("eps", "arl", "pensi", "afili", "caja", "seguridad social")
                    )
                    else "personales"
                )
            alertas.append({
                "clave": f"{tipo.lower()}:{registro.pk}",
                "tipo": tipo,
                "titulo": getattr(registro, "tipo_contrato", None) or registro.titulo,
                "empleado": nombre_empleado,
                "empleado_id": empleado.pk,
                "fecha": fecha.isoformat(),
                "dias_restantes": dias,
                "nivel": "7" if dias <= 7 else "15" if dias <= 15 else "30",
                "url": f"#persona/{registro.empleado_id}/{url_tab}",
            })
    for documento in documentos_empresa:
        dias = (documento.fecha_vencimiento - hoy).days
        alertas.append({
            "clave": f"documento-empresa:{documento.pk}",
            "tipo": "Documento corporativo",
            "titulo": documento.titulo,
            "empleado": "",
            "empleado_id": None,
            "fecha": documento.fecha_vencimiento.isoformat(),
            "dias_restantes": dias,
            "nivel": "7" if dias <= 7 else "15" if dias <= 15 else "30",
            "url": "#documentos",
        })
    for entrega in entregas:
        fecha = entrega.fecha_vencimiento
        dias = (fecha - hoy).days
        if not hoy <= fecha <= limite:
            continue
        nombre_empleado = " ".join(
            (entrega.empleado.nombres, entrega.empleado.apellidos)
        ).strip()
        alertas.append({
            "clave": f"dotacion:{entrega.pk}",
            "tipo": "Dotación",
            "titulo": entrega.item,
            "empleado": nombre_empleado,
            "empleado_id": entrega.empleado_id,
            "fecha": fecha.isoformat(),
            "dias_restantes": dias,
            "nivel": "7" if dias <= 7 else "15" if dias <= 15 else "30",
            "url": f"#persona/{entrega.empleado_id}/dotacion",
        })
    return sorted(alertas, key=lambda alerta: alerta["dias_restantes"])
