from urllib.parse import urlsplit

import requests
from django.conf import settings


UPSTREAM_ERROR_MESSAGES = {
    400: "La API de Shalom Biladi rechazó la solicitud.",
    401: "La API de Shalom Biladi rechazó la credencial de integración.",
    405: "La API de Shalom Biladi no permite este método para el recurso.",
    404: "El recurso solicitado no existe en Shalom Biladi.",
    413: "La solicitud excede el tamaño permitido por Shalom Biladi.",
    415: "La API de Shalom Biladi no admite el formato enviado.",
    422: "La API de Shalom Biladi rechazó los datos enviados.",
    503: "La API de Shalom Biladi no está disponible temporalmente.",
}


class ShalomBiladiApiError(Exception):
    def __init__(self, upstream_status=None, *, unavailable=False):
        if unavailable:
            self.status_code = 503
            self.detail = "La integración con Shalom Biladi no está configurada o disponible."
            self.upstream_status = None
        else:
            self.detail = UPSTREAM_ERROR_MESSAGES.get(
                upstream_status, "La API de Shalom Biladi devolvió un error."
            )
            self.upstream_status = upstream_status
            # Do not expose an upstream 401 as a GesDoc session failure.
            self.status_code = upstream_status if upstream_status != 401 and upstream_status in {
                400, 404, 405, 413, 415, 422, 503
            } else 502
        super().__init__(self.detail)

    def as_response(self):
        payload = {"detail": self.detail}
        if self.upstream_status is not None:
            payload["upstream_status"] = self.upstream_status
        return payload


class ShalomBiladiClient:
    timeout = (5, 20)

    def __init__(self, base_url=None, token=None):
        self.base_url = settings.SHALOM_BILADI_API_BASE_URL if base_url is None else base_url
        self.token = settings.SHALOM_BILADI_API_TOKEN if token is None else token

    def _validate_configuration(self):
        if not self.base_url or not self.token:
            raise ShalomBiladiApiError(unavailable=True)
        try:
            parts = urlsplit(self.base_url)
        except ValueError as error:
            raise ShalomBiladiApiError(unavailable=True) from error
        if (
            parts.scheme not in {"https", "http"}
            or not parts.netloc
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
            or (not settings.DEBUG and parts.scheme != "https")
        ):
            raise ShalomBiladiApiError(unavailable=True)

    def request(self, method, params, payload=None, *, binary=False):
        self._validate_configuration()
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/pdf" if binary else "application/json",
        }
        try:
            response = requests.request(
                method=method,
                url=self.base_url,
                params=params,
                json=payload,
                headers=headers,
                timeout=self.timeout,
                allow_redirects=False,
            )
        except requests.RequestException as error:
            raise ShalomBiladiApiError(unavailable=True) from error

        if not 200 <= response.status_code < 300:
            raise ShalomBiladiApiError(response.status_code)
        if binary:
            if not response.content.startswith(b"%PDF-"):
                raise ShalomBiladiApiError(502)
            return response.status_code, response.content
        if response.status_code == 204 or not response.content:
            return response.status_code, None
        try:
            return response.status_code, response.json()
        except ValueError as error:
            raise ShalomBiladiApiError(502) from error
