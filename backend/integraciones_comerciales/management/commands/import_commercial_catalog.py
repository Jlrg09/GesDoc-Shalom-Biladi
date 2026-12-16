from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from integraciones_comerciales.client import ShalomBiladiApiError, ShalomBiladiClient
from integraciones_comerciales.models import ProyectoComercial, VacanteComercial
from integraciones_comerciales.traduccion import solicitar_traduccion


class Command(BaseCommand):
    help = "Importa vacantes y proyectos existentes desde la API de Shalom Biladi."
    page_size = 100

    def handle(self, *args, **options):
        client = ShalomBiladiClient()
        jobs = self._fetch_all(client, "jobs")
        projects = self._fetch_all(client, "projects")
        imported_jobs = 0
        imported_projects = 0

        with transaction.atomic():
            for record in jobs:
                imported_jobs += self._import_job(record)
            for record in projects:
                imported_projects += self._import_project(record)

        self.stdout.write(self.style.SUCCESS(
            f"Catálogo sincronizado: {imported_jobs} vacantes nuevas, "
            f"{imported_projects} proyectos nuevos."
        ))

    def _fetch_all(self, client, resource):
        records = []
        offset = 0
        while True:
            try:
                _, response = client.request(
                    "GET",
                    {"resource": resource, "limit": self.page_size, "offset": offset},
                )
            except ShalomBiladiApiError as error:
                raise CommandError(
                    f"No fue posible importar {resource}: {error.detail}"
                ) from error

            if not isinstance(response, dict) or not isinstance(response.get("data"), list):
                raise CommandError(f"La API devolvió una lista inválida para {resource}.")
            page = response["data"]
            records.extend(page)
            if len(page) < self.page_size:
                return records
            offset += self.page_size

    @staticmethod
    def _localized(value, field, record_id):
        if not isinstance(value, dict):
            raise CommandError(
                f"El campo traducible {field} no es válido en el registro {record_id}."
            )
        return {
            language: text.strip()
            for language, text in value.items()
            if language in {"es", "en", "pt", "fr"}
            and isinstance(text, str)
        }

    @staticmethod
    def _source_id(record):
        try:
            source_id = int(record["id"])
        except (KeyError, TypeError, ValueError) as error:
            raise CommandError("La API devolvió un identificador de registro inválido.") from error
        if source_id < 1:
            raise CommandError("La API devolvió un identificador de registro inválido.")
        return source_id

    def _translation_options(self):
        return {
            "auto_traducir": False,
            "modo_traduccion": "asincrono",
            "idioma_base": settings.TRANSLATION_BASE_LANGUAGE,
            "idiomas_destino": [
                language for language in settings.TRANSLATION_ACTIVE_LANGUAGES
                if language != settings.TRANSLATION_BASE_LANGUAGE
            ],
        }

    def _import_job(self, record):
        source_id = self._source_id(record)
        job, created = VacanteComercial.objects.get_or_create(
            api_source_id=source_id,
            defaults={
                "area": record.get("area", ""),
                "location": record.get("location", ""),
                "title": self._localized(record.get("title"), "title", source_id),
                "requirements": self._localized(
                    record.get("reqs", record.get("requirements")),
                    "requirements",
                    source_id,
                ),
                "contract_type": self._localized(
                    record.get("contract", record.get("contract_type")),
                    "contract_type",
                    source_id,
                ),
                "status": record.get("status", VacanteComercial.Estado.ABIERTA),
                "idioma_base": settings.TRANSLATION_BASE_LANGUAGE,
                "idiomas_destino": [
                    language for language in settings.TRANSLATION_ACTIVE_LANGUAGES
                    if language != settings.TRANSLATION_BASE_LANGUAGE
                ],
            },
        )
        if created:
            solicitar_traduccion(job, self._translation_options())
        return int(created)

    def _import_project(self, record):
        source_id = self._source_id(record)
        project, created = ProyectoComercial.objects.get_or_create(
            api_source_id=source_id,
            defaults={
                "category": record.get("category", ""),
                "status": record.get("status", ""),
                "location": record.get("location", ""),
                "area": self._localized(record.get("area"), "area", source_id),
                "norm": self._localized(record.get("norm"), "norm", source_id),
                "year": record.get("year", 0),
                "title": self._localized(record.get("title"), "title", source_id),
                "short": self._localized(record.get("short"), "short", source_id),
                "scope": self._localized(record.get("scope"), "scope", source_id),
                "visibility": record.get(
                    "visibility", ProyectoComercial.Visibilidad.PUBLICADO
                ),
                "idioma_base": settings.TRANSLATION_BASE_LANGUAGE,
                "idiomas_destino": [
                    language for language in settings.TRANSLATION_ACTIVE_LANGUAGES
                    if language != settings.TRANSLATION_BASE_LANGUAGE
                ],
            },
        )
        if created:
            solicitar_traduccion(project, self._translation_options())
        return int(created)
