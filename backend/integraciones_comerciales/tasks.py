from celery import shared_task

from .traduccion import traducir_por_identificador


@shared_task(name="integraciones_comerciales.traducir_registro")
def traducir_registro_comercial(model_label, record_id, auto_traducir=False):
    traducir_por_identificador(model_label, record_id, auto_traducir)
