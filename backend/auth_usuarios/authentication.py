import requests
from django.conf import settings
from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication
from auth_usuarios.models import UsuarioGesDoc


class OIDCUserInfoAuthentication(BaseAuthentication):
    """Valida el access token opaco consultando el endpoint UserInfo de Auth."""

    def authenticate(self, request):
        authorization = request.headers.get("Authorization", "")
        if not authorization.startswith("Bearer "):
            return None

        access_token = authorization[7:].strip()
        if not access_token:
            raise exceptions.AuthenticationFailed("El access token OIDC está vacío.")
        if not settings.OIDC_USERINFO_URL:
            raise exceptions.APIException("La URL OIDC UserInfo no está configurada.")

        try:
            response = requests.get(
                settings.OIDC_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
                timeout=5,
            )
        except requests.RequestException as error:
            unavailable = exceptions.APIException("No fue posible consultar OIDC UserInfo.")
            unavailable.status_code = 503
            raise unavailable from error

        if response.status_code in {401, 403}:
            raise exceptions.AuthenticationFailed("El access token OIDC expiró o no es válido.")
        if not response.ok:
            unavailable = exceptions.APIException("OIDC UserInfo no está disponible.")
            unavailable.status_code = 503
            raise unavailable
        try:
            identity = response.json()
        except ValueError as error:
            unavailable = exceptions.APIException("OIDC UserInfo devolvió una respuesta inválida.")
            unavailable.status_code = 503
            raise unavailable from error

        subject = identity.get("sub") if isinstance(identity, dict) else None
        if not isinstance(subject, str) or not subject:
            raise exceptions.AuthenticationFailed("OIDC UserInfo no devolvió un subject válido.")
        try:
            user = UsuarioGesDoc.objects.get(external_id=subject, is_active=True)
        except UsuarioGesDoc.DoesNotExist as error:
            raise exceptions.PermissionDenied("El usuario no está habilitado en GesDoc.") from error
        return user, None

    def authenticate_header(self, request):
        return "Bearer"
