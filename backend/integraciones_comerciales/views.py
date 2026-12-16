from django.http import HttpResponse
from django.conf import settings
from rest_framework import exceptions, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from auth_usuarios.permissions import EsAdminORRHH
from integraciones_comerciales.client import ShalomBiladiApiError, ShalomBiladiClient
from integraciones_comerciales.models import ProyectoComercial, VacanteComercial
from integraciones_comerciales.serializers import (
    ProyectoComercialSerializer,
    VacanteComercialSerializer,
)
from integraciones_comerciales.traduccion import solicitar_traduccion, traducir_contenido
from services.traductor import ErrorTraductor, TraductorService


READABLE_RESOURCES = {"jobs", "projects", "quotes", "applications"}
CREATABLE_RESOURCES = {"jobs", "projects"}
STATUS_CHOICES = {
    "jobs": {"open", "closed"},
    "projects": {"En ejecución", "Finalizada"},
    "quotes": {"new", "in_progress", "contacted", "won", "lost"},
    "applications": {"new", "reviewing", "interview", "selected", "rejected"},
}
AUDIT_ENTITY_TYPES = {"job", "quote", "application", "project"}
AREAS = {"Acabados", "Eléctricas", "Limpieza"}
PROJECT_CATEGORIES = {"Drywall", "Pintura", "Eléctricas", "Limpieza"}
PROJECT_VISIBILITIES = {"published", "archived"}
LANGUAGES = {"es", "en", "pt", "fr"}
TRANSLATED_FIELDS = {
    "jobs": {"title", "requirements", "contract_type"},
    "projects": {"area", "norm", "title", "short", "scope"},
}
WRITABLE_FIELDS = {
    "jobs": {"area", "title", "requirements", "contract_type", "location", "status"},
    "projects": {
        "category", "status", "location", "area", "norm", "year",
        "title", "short", "scope", "visibility",
    },
}
CREATE_REQUIRED_FIELDS = {
    "jobs": {"area", "location", "title", "requirements", "contract_type"},
    "projects": {
        "category", "status", "location", "area", "norm", "year",
        "title", "short", "scope",
    },
}
LIST_FILTERS = {
    "jobs": {"area"},
    "projects": {"category", "status"},
}


def _positive_integer(value, name, minimum=0):
    try:
        parsed = int(value)
    except (TypeError, ValueError) as error:
        raise exceptions.ValidationError({name: "Debe ser un número entero."}) from error
    if parsed < minimum:
        raise exceptions.ValidationError({name: f"Debe ser mayor o igual a {minimum}."})
    return parsed


def _pagination_params(query_params, allowed_filters=()):
    allowed = {"limit", "offset", *allowed_filters}
    unknown = set(query_params.keys()) - allowed
    if unknown:
        raise exceptions.ValidationError({"query": "Hay parámetros de consulta no admitidos."})

    limit = _positive_integer(query_params.get("limit", 50), "limit", minimum=1)
    if limit > 100:
        raise exceptions.ValidationError({"limit": "El límite máximo permitido es 100."})
    offset = _positive_integer(query_params.get("offset", 0), "offset")
    params = {"limit": limit, "offset": offset}
    for key in allowed_filters:
        if key in query_params and query_params[key] != "":
            params[key] = query_params[key]
    return params


class ComercialResourceView(APIView):
    permission_classes = [EsAdminORRHH]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.client = ShalomBiladiClient()

    def get(self, request, resource, resource_id=None):
        if resource not in {*READABLE_RESOURCES, "audit"}:
            raise exceptions.NotFound("El recurso comercial solicitado no existe.")
        if resource == "audit":
            params = _pagination_params(request.query_params, ("entity_type", "entity_id"))
            entity_type = params.get("entity_type")
            entity_id = params.get("entity_id")
            if entity_type and entity_type not in AUDIT_ENTITY_TYPES:
                raise exceptions.ValidationError({
                    "entity_type": "El tipo debe ser job, quote, application o project."
                })
            if entity_id is not None:
                params["entity_id"] = _positive_integer(entity_id, "entity_id", minimum=1)
            if bool(entity_type) != (entity_id is not None):
                raise exceptions.ValidationError({
                    "entity_id": "entity_type y entity_id deben enviarse juntos."
                })
            return self._request("GET", {"resource": "audit", **params})

        if resource_id is not None:
            if resource not in {"jobs", "projects"}:
                raise exceptions.MethodNotAllowed("GET")
            params = {"id": _positive_integer(resource_id, "id", minimum=1)}
        else:
            params = _pagination_params(
                request.query_params, LIST_FILTERS.get(resource, ())
            )
            if resource == "jobs" and params.get("area") not in {None, *AREAS}:
                raise exceptions.ValidationError({"area": "El área no es válida."})
            if resource == "projects":
                if params.get("category") not in {None, *PROJECT_CATEGORIES}:
                    raise exceptions.ValidationError({"category": "La categoría no es válida."})
                if params.get("status") not in {None, *STATUS_CHOICES["projects"]}:
                    raise exceptions.ValidationError({"status": "El estado no es válido."})
        return self._request("GET", {"resource": resource, **params})

    def post(self, request, resource):
        if resource not in CREATABLE_RESOURCES:
            raise exceptions.MethodNotAllowed("POST")
        if not isinstance(request.data, dict):
            raise exceptions.ValidationError({"detail": "El cuerpo debe ser un objeto JSON."})
        self._validate_write_payload(resource, request.data, create=True)
        try:
            payload = self._complete_translations(resource, request.data)
        except ErrorTraductor:
            return Response(
                {"detail": "No fue posible completar las traducciones del contenido."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return self._request("POST", {"resource": resource}, payload)

    def patch(self, request, resource, resource_id):
        if resource not in READABLE_RESOURCES:
            raise exceptions.NotFound("El recurso comercial solicitado no existe.")
        if not isinstance(request.data, dict) or not request.data:
            raise exceptions.ValidationError({"detail": "El cuerpo debe ser un objeto JSON no vacío."})
        if resource in STATUS_CHOICES:
            if resource in {"quotes", "applications"} and set(request.data) != {"status"}:
                raise exceptions.ValidationError({"status": "Solo se permite actualizar el estado."})
            if "status" in request.data and request.data["status"] not in STATUS_CHOICES[resource]:
                raise exceptions.ValidationError({"status": "El estado no es válido."})
        if resource in CREATABLE_RESOURCES:
            self._validate_write_payload(resource, request.data)
            try:
                payload = self._complete_translations(resource, request.data)
            except ErrorTraductor:
                return Response(
                    {"detail": "No fue posible completar las traducciones del contenido."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
        else:
            payload = request.data
        return self._request(
            "PATCH",
            {"resource": resource, "id": _positive_integer(resource_id, "id", minimum=1)},
            payload,
        )

    def delete(self, request, resource, resource_id):
        if resource not in CREATABLE_RESOURCES:
            raise exceptions.MethodNotAllowed("DELETE")
        return self._request(
            "DELETE",
            {"resource": resource, "id": _positive_integer(resource_id, "id", minimum=1)},
        )

    @staticmethod
    def _validate_write_payload(resource, payload, *, create=False):
        allowed = WRITABLE_FIELDS[resource]
        if create and resource == "jobs":
            allowed = allowed - {"status"}
        unknown = set(payload) - allowed
        if unknown:
            raise exceptions.ValidationError({
                "detail": "El cuerpo incluye campos que no se pueden actualizar."
            })
        if create:
            missing = CREATE_REQUIRED_FIELDS[resource] - set(payload)
            if missing:
                raise exceptions.ValidationError({
                    field: "Este campo es obligatorio." for field in sorted(missing)
                })

        if "area" in payload and resource == "jobs" and payload["area"] not in AREAS:
            raise exceptions.ValidationError({"area": "El área no es válida."})
        if "category" in payload and payload["category"] not in PROJECT_CATEGORIES:
            raise exceptions.ValidationError({"category": "La categoría no es válida."})
        if "status" in payload and payload["status"] not in STATUS_CHOICES[resource]:
            raise exceptions.ValidationError({"status": "El estado no es válido."})
        if (
            "visibility" in payload
            and payload["visibility"] not in PROJECT_VISIBILITIES
        ):
            raise exceptions.ValidationError({"visibility": "La visibilidad no es válida."})
        if "year" in payload:
            year = payload["year"]
            if isinstance(year, bool) or not isinstance(year, int) or not 1900 <= year <= 2100:
                raise exceptions.ValidationError({"year": "Debe estar entre 1900 y 2100."})

        for field in TRANSLATED_FIELDS[resource] & set(payload):
            translations = payload[field]
            if (
                not isinstance(translations, dict)
                or not set(translations).issubset(LANGUAGES)
                or any(not isinstance(value, str) for value in translations.values())
            ):
                raise exceptions.ValidationError({
                    field: "Envía textos de traducción como un objeto es/en/pt/fr."
                })
            missing_languages = {
                language for language in LANGUAGES
                if not translations.get(language, "").strip()
            }
            if missing_languages and not translations.get("es", "").strip():
                raise exceptions.ValidationError({
                    field: "Incluye el texto en español para generar las traducciones faltantes."
                })

    @staticmethod
    def _complete_translations(resource, payload):
        complete_payload = dict(payload)
        translator = None
        for field in TRANSLATED_FIELDS[resource] & set(payload):
            translations = dict(payload[field])
            missing_languages = [
                language for language in ("en", "pt", "fr")
                if not translations.get(language, "").strip()
            ]
            if missing_languages:
                if translator is None:
                    translator = TraductorService()
                generated = translator.traducir(
                    translations["es"].strip(), "es", missing_languages
                )
                for language in missing_languages:
                    value = generated.get(language)
                    if not isinstance(value, str) or not value.strip():
                        raise ErrorTraductor("El proveedor devolvió una traducción incompleta.")
                    translations[language] = value.strip()
            complete_payload[field] = translations
        return complete_payload

    def _request(self, method, params, payload=None):
        try:
            status, data = self.client.request(method, params, payload)
        except ShalomBiladiApiError as error:
            return Response(error.as_response(), status=error.status_code)
        return Response(data, status=status)


class PostulacionCvView(APIView):
    permission_classes = [EsAdminORRHH]

    def get(self, request, application_id):
        client = ShalomBiladiClient()
        try:
            status, data = client.request(
                "GET",
                {"resource": "applications", "id": application_id, "attachment": "cv"},
                binary=True,
            )
        except ShalomBiladiApiError as error:
            return Response(error.as_response(), status=error.status_code)
        response = HttpResponse(data, status=status, content_type="application/pdf")
        response["Content-Disposition"] = (
            f'attachment; filename="cv-postulacion-{application_id}.pdf"'
        )
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class ComercialPagination(LimitOffsetPagination):
    default_limit = 50
    max_limit = 100

    def get_paginated_response(self, data):
        return Response({
            "data": data,
            "limit": self.limit,
            "offset": self.offset,
            "total": self.count,
        })


class ContenidoComercialViewSet(viewsets.ModelViewSet):
    pagination_class = ComercialPagination

    def get_permissions(self):
        if self.action == "list":
            return [permissions.AllowAny()]
        return [EsAdminORRHH()]

    def _translation_options(self, serializer):
        return serializer.context.get("opciones_traduccion", {
            "auto_traducir": False,
            "modo_traduccion": "asincrono",
            "idioma_base": settings.TRANSLATION_BASE_LANGUAGE,
            "idiomas_destino": [
                language for language in settings.TRANSLATION_ACTIVE_LANGUAGES
                if language != settings.TRANSLATION_BASE_LANGUAGE
            ],
        })

    def perform_create(self, serializer):
        options = self._translation_options(serializer)
        instance = serializer.save(
            creado_por=self.request.user,
            actualizado_por=self.request.user,
        )
        instance = solicitar_traduccion(instance, options)
        if (
            instance.api_source_id is None
            and instance.estado_traduccion == instance.EstadoTraduccion.COMPLETADO
        ):
            traducir_contenido(instance, options["auto_traducir"])

    def perform_update(self, serializer):
        options = self._translation_options(serializer)
        instance = serializer.save(actualizado_por=self.request.user)
        solicitar_traduccion(instance, options)

    def _metadata(self, instance):
        return {
            "id": instance.pk,
            "estado_traduccion": instance.estado_traduccion,
            "traducido_automaticamente": instance.traducido_automaticamente,
            "idioma_base": instance.idioma_base,
            "idiomas_destino": instance.idiomas_destino,
            "error_traduccion": instance.error_traduccion,
        }

    @action(detail=True, methods=["get", "post"], url_path="traduccion")
    def traduccion(self, request, pk=None):
        instance = self.get_object()
        if request.method == "GET":
            return Response(self._metadata(instance))
        if not isinstance(request.data, dict):
            raise exceptions.ValidationError({"detail": "El cuerpo debe ser un objeto JSON."})

        auto_traducir = request.data.get("auto_traducir", True)
        modo = request.data.get("modo_traduccion", "asincrono")
        if not isinstance(auto_traducir, bool):
            raise exceptions.ValidationError({"auto_traducir": "Debe ser booleano."})
        if modo not in {"asincrono", "inmediato"}:
            raise exceptions.ValidationError({
                "modo_traduccion": "Usa 'asincrono' o 'inmediato'."
            })
        options = {
            "auto_traducir": auto_traducir,
            "modo_traduccion": modo,
            "idioma_base": instance.idioma_base,
            "idiomas_destino": instance.idiomas_destino,
        }
        instance = solicitar_traduccion(instance, options)
        response_status = (
            status.HTTP_200_OK if modo == "inmediato" else status.HTTP_202_ACCEPTED
        )
        return Response(self._metadata(instance), status=response_status)


class VacanteComercialViewSet(ContenidoComercialViewSet):
    serializer_class = VacanteComercialSerializer

    def get_queryset(self):
        queryset = VacanteComercial.objects.all()
        if not (
            self.request.user.is_authenticated
            and getattr(self.request.user, "rol_efectivo", "") in {"ADMIN", "RRHH"}
        ):
            queryset = queryset.filter(status=VacanteComercial.Estado.ABIERTA)
        return queryset

    def perform_destroy(self, instance):
        instance.status = VacanteComercial.Estado.CERRADA
        instance.save(update_fields=["status", "updated_at"])


class ProyectoComercialViewSet(ContenidoComercialViewSet):
    serializer_class = ProyectoComercialSerializer

    def get_queryset(self):
        queryset = ProyectoComercial.objects.all()
        if not (
            self.request.user.is_authenticated
            and getattr(self.request.user, "rol_efectivo", "") in {"ADMIN", "RRHH"}
        ):
            queryset = queryset.filter(visibility=ProyectoComercial.Visibilidad.PUBLICADO)
        return queryset

    def perform_destroy(self, instance):
        instance.visibility = ProyectoComercial.Visibilidad.ARCHIVADO
        instance.save(update_fields=["visibility", "updated_at"])
