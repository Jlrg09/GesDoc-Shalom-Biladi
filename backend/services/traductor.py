import hashlib
import ipaddress
import json
import logging
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.core.cache import caches
from django_redis.exceptions import ConnectionInterrupted
from redis.exceptions import RedisError


logger = logging.getLogger(__name__)


def _get_translation_cache():
    return caches["translation"]


class ErrorTraductor(Exception):
    """Error de proveedor sin texto traducido, credenciales ni datos de entrada."""


class TraductorService:
    LANGUAGE_NAMES = {
        "es": "español",
        "en": "inglés",
        "pt": "portugués",
        "fr": "francés",
    }
    TARGET_TERM_GUIDANCE = {
        "en": "Use 'drywall' for gypsum-board construction.",
        "pt": "Use 'drywall' for gypsum-board construction; do not change it to wood.",
        "fr": (
            "Translate gypsum-board construction as 'cloisons sèches' or "
            "'plaques de plâtre'; do not leave 'drywall' untranslated."
        ),
    }
    CONTEXTO_DOMINIO = (
        "Shalom Biladi / Shalom Constructor S.A.S., empresa colombiana de "
        "construcción y acabados finos: drywall, pintura, instalaciones eléctricas, "
        "limpieza profunda, cargos operativos y HSEQ. Conserva términos técnicos, "
        "unidades, nombres propios y el sentido profesional del texto."
    )

    def traducir(self, texto, idioma_origen, idiomas_destino):
        if not isinstance(texto, str) or not texto.strip():
            return {}

        idiomas = tuple(sorted(set(idiomas_destino) - {idioma_origen}))
        if not idiomas:
            return {}

        traducciones = {}
        pendientes = []
        translation_cache = _get_translation_cache()
        for idioma in idiomas:
            key = self._cache_key(texto, idioma_origen, idioma)
            try:
                cached = translation_cache.get(key)
            except (ConnectionInterrupted, RedisError) as error:
                logger.warning("Translation cache unavailable (%s).", type(error).__name__)
                cached = None
            if isinstance(cached, str) and cached.strip():
                traducciones[idioma] = cached
            else:
                pendientes.append(idioma)

        if pendientes:
            for idioma in pendientes:
                generadas = self._consultar_proveedor(texto, idioma_origen, [idioma])
                traduccion = generadas[idioma].strip()
                traducciones[idioma] = traduccion
                try:
                    translation_cache.set(
                        self._cache_key(texto, idioma_origen, idioma),
                        traduccion,
                        timeout=settings.TRANSLATION_CACHE_TIMEOUT,
                    )
                except (ConnectionInterrupted, RedisError) as error:
                    logger.warning("Translation cache write failed (%s).", type(error).__name__)

        return traducciones

    def _cache_key(self, texto, idioma_origen, idioma_destino):
        fingerprint = "\0".join((
            settings.TRANSLATION_PROVIDER_URL,
            settings.TRANSLATION_MODEL,
            idioma_origen,
            idioma_destino,
            texto,
        ))
        digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()
        return f"shalom-translation:{digest}"

    def _consultar_proveedor(self, texto, idioma_origen, idiomas_destino):
        endpoint = settings.TRANSLATION_PROVIDER_URL
        model = settings.TRANSLATION_MODEL
        if not endpoint or not model:
            raise ErrorTraductor("El proveedor de traducción no está configurado.")
        try:
            endpoint_parts = urlsplit(endpoint)
            host = endpoint_parts.hostname or ""
        except ValueError as error:
            raise ErrorTraductor("La URL del proveedor de traducción no es válida.") from error
        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = host.lower() in {"localhost", "host.docker.internal"}
        if (
            endpoint_parts.scheme != "http"
            or not endpoint_parts.netloc
            or not is_loopback
            or endpoint_parts.username is not None
            or endpoint_parts.password is not None
            or endpoint_parts.query
            or endpoint_parts.fragment
        ):
            raise ErrorTraductor("El proveedor de traducción debe estar en el equipo local.")

        source_name = self.LANGUAGE_NAMES.get(idioma_origen, idioma_origen)
        target_language = idiomas_destino[0]
        target_name = self.LANGUAGE_NAMES.get(target_language, target_language)
        terminology = self.TARGET_TERM_GUIDANCE.get(
            target_language,
            "Use standard terminology for construction, finishing work, and HSEQ.",
        )
        format_schema = {
            "type": "object",
            "properties": {
                language: {"type": "string"}
                for language in idiomas_destino
            },
            "required": list(idiomas_destino),
            "additionalProperties": False,
        }
        payload = {
            "model": model,
            "stream": False,
            "think": False,
            "format": format_schema,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"You are a professional translator for construction job "
                        f"postings. Translate the text from {source_name} into "
                        f"{target_name}. Write only in {target_name}. {terminology} "
                        "Preserve names, measurements, and the HSEQ acronym; do not "
                        "invent details. Return only the translation required by the "
                        "JSON schema. " + self.CONTEXTO_DOMINIO
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {"texto": texto},
                        ensure_ascii=False,
                    ),
                },
            ],
            "options": {"temperature": 0.1},
        }
        try:
            response = requests.post(
                endpoint,
                json=payload,
                headers={"Accept": "application/json"},
                timeout=settings.TRANSLATION_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
            response.raise_for_status()
            body = response.json()
            content = body["message"]["content"]
            if not isinstance(content, str):
                raise ValueError("Invalid provider response")
            translations = json.loads(content)
        except (
            requests.RequestException,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
        ) as error:
            logger.warning("Translation provider request failed (%s).", type(error).__name__)
            raise ErrorTraductor("El proveedor de traducción no está disponible.") from error

        if not isinstance(translations, dict):
            raise ErrorTraductor("El proveedor devolvió un formato de traducción inválido.")
        result = {}
        for language in idiomas_destino:
            value = translations.get(language)
            if not isinstance(value, str) or not value.strip():
                raise ErrorTraductor("El proveedor devolvió una traducción incompleta.")
            result[language] = value.strip()
        return result
