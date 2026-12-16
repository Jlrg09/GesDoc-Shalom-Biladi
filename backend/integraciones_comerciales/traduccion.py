import logging
from copy import deepcopy

from django.conf import settings
from django.db import transaction
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError

from integraciones_comerciales.client import ShalomBiladiApiError, ShalomBiladiClient
from services.traductor import ErrorTraductor, TraductorService

from .models import ProyectoComercial, VacanteComercial


logger = logging.getLogger(__name__)
TRANSLATABLE_FIELDS = {
    VacanteComercial: ("title", "requirements", "contract_type"),
    ProyectoComercial: ("area", "norm", "title", "short", "scope"),
}
MODELS_BY_RESOURCE = {
    "jobs": VacanteComercial,
    "projects": ProyectoComercial,
}


def _translation_plan(instance, auto_traducir):
    plan = {}
    generated = instance.campos_traducidos_automaticamente
    active_languages = instance.idiomas_destino + [instance.idioma_base]

    for field in TRANSLATABLE_FIELDS[type(instance)]:
        values = getattr(instance, field)
        source_language = instance.idioma_base
        source_text = values.get(source_language, "")
        if not isinstance(source_text, str) or not source_text.strip():
            source_language = next(
                (
                    language for language in active_languages
                    if isinstance(values.get(language), str) and values[language].strip()
                ),
                "",
            )
            source_text = values.get(source_language, "")
        if not source_language or not source_text.strip():
            continue

        automatic_for_field = generated.get(field, {})
        targets = []
        for language in instance.idiomas_destino:
            if language == source_language:
                continue
            current = values.get(language, "")
            is_empty = not isinstance(current, str) or not current.strip()
            is_previous_automatic = (
                auto_traducir
                and automatic_for_field.get(language) == current
                and bool(current)
            )
            if is_empty or is_previous_automatic:
                targets.append(language)
        if targets:
            plan[field] = {
                "source_language": source_language,
                "source_text": source_text.strip(),
                "targets": targets,
            }
    return plan


def _mark_failure(instance, message):
    instance.estado_traduccion = instance.EstadoTraduccion.ERROR
    instance.error_traduccion = message
    instance.save(update_fields=["estado_traduccion", "error_traduccion", "updated_at"])


def _update_generated_flag(instance):
    generated = instance.campos_traducidos_automaticamente
    has_current_generated_text = any(
        getattr(instance, field).get(language) == text
        for field, translations in generated.items()
        if field in TRANSLATABLE_FIELDS[type(instance)]
        for language, text in translations.items()
    )
    instance.traducido_automaticamente = has_current_generated_text


def traducir_contenido(instance, auto_traducir=False):
    instance.estado_traduccion = instance.EstadoTraduccion.PROCESANDO
    instance.error_traduccion = ""
    instance.save(update_fields=["estado_traduccion", "error_traduccion", "updated_at"])
    plan = _translation_plan(instance, auto_traducir)
    if not plan:
        instance.estado_traduccion = (
            instance.EstadoTraduccion.PROCESANDO
            if instance.api_source_id is None
            else instance.EstadoTraduccion.COMPLETADO
        )
        _update_generated_flag(instance)
        instance.save(update_fields=[
            "estado_traduccion", "traducido_automaticamente", "updated_at"
        ])
    else:
        translator = TraductorService()
        results = {}
        try:
            for field, item in plan.items():
                results[field] = translator.traducir(
                    item["source_text"], item["source_language"], item["targets"]
                )
        except ErrorTraductor:
            logger.warning(
                "Commercial translation failed for %s record %s.",
                type(instance).__name__,
                instance.pk,
            )
            _mark_failure(instance, "El proveedor de traducción no está disponible.")
            return instance

        instance.refresh_from_db()
        generated = deepcopy(instance.campos_traducidos_automaticamente)
        for field, translations in results.items():
            current_values = getattr(instance, field).copy()
            item = plan[field]
            current_source = current_values.get(item["source_language"], "")
            if (
                not isinstance(current_source, str)
                or current_source.strip() != item["source_text"]
            ):
                continue
            generated_for_field = generated.setdefault(field, {})
            for language, translated_text in translations.items():
                current_value = current_values.get(language, "")
                previous_generated = generated_for_field.get(language)
                can_fill = not isinstance(current_value, str) or not current_value.strip()
                can_replace_generated = (
                    auto_traducir
                    and previous_generated is not None
                    and current_value == previous_generated
                )
                if can_fill or can_replace_generated:
                    current_values[language] = translated_text
                    generated_for_field[language] = translated_text
            setattr(instance, field, current_values)
            if not generated_for_field:
                generated.pop(field, None)

        instance.campos_traducidos_automaticamente = generated
        instance.estado_traduccion = (
            instance.EstadoTraduccion.PROCESANDO
            if instance.api_source_id is None
            else instance.EstadoTraduccion.COMPLETADO
        )
        instance.error_traduccion = ""
        _update_generated_flag(instance)
        instance.save(update_fields=[
            *results.keys(),
            "campos_traducidos_automaticamente",
            "traducido_automaticamente",
            "estado_traduccion",
            "error_traduccion",
            "updated_at",
        ])

    if instance.api_source_id is None:
        if isinstance(instance, VacanteComercial):
            resource = "jobs"
            payload = {
                "area": instance.area,
                "location": instance.location,
                "title": instance.title,
                "requirements": instance.requirements,
                "contract_type": instance.contract_type,
            }
        elif isinstance(instance, ProyectoComercial):
            resource = "projects"
            payload = {
                "category": instance.category,
                "status": instance.status,
                "location": instance.location,
                "area": instance.area,
                "norm": instance.norm,
                "year": instance.year,
                "title": instance.title,
                "short": instance.short,
                "scope": instance.scope,
            }
        else:
            return instance

        try:
            _, remote_data = ShalomBiladiClient().request(
                "POST", {"resource": resource}, payload
            )
        except ShalomBiladiApiError as error:
            logger.warning(
                "Commercial API create failed for %s record %s (upstream HTTP %s).",
                type(instance).__name__,
                instance.pk,
                error.upstream_status,
            )
            _mark_failure(
                instance,
                "No fue posible guardar el contenido en la base de datos comercial.",
            )
            return instance

        remote_record = remote_data.get("data", remote_data) if isinstance(remote_data, dict) else None
        if isinstance(remote_record, list):
            remote_record = remote_record[0] if remote_record else None
        try:
            remote_id = int(remote_record["id"])
        except (KeyError, TypeError, ValueError):
            logger.warning(
                "Commercial API create response did not contain an ID for %s record %s.",
                type(instance).__name__,
                instance.pk,
            )
            _mark_failure(
                instance,
                "La API comercial no confirmó el registro creado.",
            )
            return instance
        if remote_id < 1:
            _mark_failure(
                instance,
                "La API comercial no confirmó el registro creado.",
            )
            return instance

        instance.api_source_id = remote_id
        instance.estado_traduccion = instance.EstadoTraduccion.COMPLETADO
        instance.error_traduccion = ""
        instance.save(update_fields=[
            "api_source_id", "estado_traduccion", "error_traduccion", "updated_at"
        ])

    return instance


def solicitar_traduccion(instance, options):
    instance.idioma_base = options["idioma_base"]
    instance.idiomas_destino = options["idiomas_destino"]
    instance.save(update_fields=["idioma_base", "idiomas_destino", "updated_at"])
    plan = _translation_plan(instance, options["auto_traducir"])
    if not plan:
        instance.estado_traduccion = instance.EstadoTraduccion.COMPLETADO
        instance.error_traduccion = ""
        _update_generated_flag(instance)
        instance.save(update_fields=[
            "estado_traduccion", "error_traduccion",
            "traducido_automaticamente", "updated_at",
        ])
        return instance

    instance.estado_traduccion = instance.EstadoTraduccion.PENDIENTE
    instance.error_traduccion = ""
    instance.save(update_fields=["estado_traduccion", "error_traduccion", "updated_at"])
    if options["modo_traduccion"] == "inmediato":
        return traducir_contenido(instance, options["auto_traducir"])

    model_label = instance._meta.label_lower

    def enqueue():
        from .tasks import traducir_registro_comercial

        try:
            traducir_registro_comercial.delay(
                model_label, instance.pk, options["auto_traducir"]
            )
        except (OperationalError, RedisError, OSError):
            logger.warning(
                "Could not enqueue translation for %s record %s.",
                type(instance).__name__,
                instance.pk,
            )
            if settings.DEBUG:
                logger.warning(
                    "Running local translation inline for %s record %s.",
                    type(instance).__name__,
                    instance.pk,
                )
                traducir_contenido(instance, options["auto_traducir"])
            else:
                _mark_failure(instance, "No fue posible encolar la traducción.")

    transaction.on_commit(enqueue)
    return instance


def traducir_por_identificador(model_label, record_id, auto_traducir=False):
    model = next(
        (candidate for candidate in MODELS_BY_RESOURCE.values()
         if candidate._meta.label_lower == model_label),
        None,
    )
    if model is None:
        return
    try:
        instance = model.objects.get(pk=record_id)
    except model.DoesNotExist:
        logger.warning("Translation task target missing for %s record %s.", model_label, record_id)
        return
    traducir_contenido(instance, auto_traducir)
