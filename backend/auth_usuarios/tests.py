from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
from requests.exceptions import Timeout
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from empresas.models import Empresa
from empleados.models import Empleado
from auth_usuarios.models import Notificacion, UsuarioGesDoc
from dotacion.models import SolicitudDotacion
from documentos.models import DocumentoEmpleado


@override_settings(OIDC_USERINFO_URL="https://auth.example.test/oauth/userinfo.php")
class AccesoOIDCTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Obra Norte", nit="900123456", tipo="Obra")
        self.empleado = Empleado.objects.create(
            empresa_asignada=self.empresa,
            tipo_documento="CC",
            numero_documento="1001",
            nombres="Ana",
            apellidos="Prueba",
            talla_camisa="M",
            talla_pantalon="10",
        )
        self.otro_empleado = Empleado.objects.create(
            empresa_asignada=self.empresa,
            tipo_documento="CC",
            numero_documento="1002",
            nombres="Luis",
            apellidos="Ejemplo",
        )
        self.colaborador = UsuarioGesDoc.objects.create_user(
            username="ana", external_id="sso-ana", rol="COLABORADOR", empleado=self.empleado
        )
        self.admin = UsuarioGesDoc.objects.create_user(
            username="admin", external_id="sso-admin", rol="ADMIN", email="admin@example.test"
        )
        self.rrhh = UsuarioGesDoc.objects.create_user(
            username="rrhh", external_id="sso-rrhh", rol="RRHH"
        )
        self.userinfo = patch("auth_usuarios.authentication.requests.get")
        self.mock_get = self.userinfo.start()
        self.mock_get.side_effect = self.validar_token
        self.addCleanup(self.userinfo.stop)

    def validar_token(self, url, headers, timeout):
        response = Mock()
        token = headers["Authorization"].removeprefix("Bearer ")
        response.json.return_value = {"sub": token, "name": "Usuario de prueba"}
        response.status_code = 200
        response.ok = True
        return response

    def cliente_oidc(self, external_id):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {external_id}")
        return client

    def test_alias_de_rol_administrador_se_normaliza_a_admin(self):
        admin = UsuarioGesDoc(
            username="admin-legacy", external_id="sso-admin-legacy", rol="Administrador"
        )

        self.assertEqual(admin.rol_efectivo, "ADMIN")

    def test_sin_access_token_me_responde_401(self):
        response = APIClient().get("/api/me/")
        self.assertEqual(response.status_code, 401)

    def test_csrf_es_publico_y_no_se_cachea(self):
        response = APIClient().get("/api/csrf/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["csrfToken"])
        self.assertIn("no-store", response["Cache-Control"])

    def test_usuario_sso_sin_cuenta_activa_en_gesdoc_recibe_403(self):
        inactivo = UsuarioGesDoc.objects.create_user(
            username="inactivo", external_id="sso-inactivo", rol="ADMIN", is_active=False
        )
        self.assertFalse(inactivo.is_active)

        for subject in ("sso-no-aprovisionado", "sso-inactivo"):
            with self.subTest(subject=subject):
                response = self.cliente_oidc(subject).get("/api/me/")
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.data["detail"], "El usuario no está habilitado en GesDoc.")

    def test_admin_puede_listar_crear_cambiar_rol_y_eliminar_cuentas(self):
        admin = self.cliente_oidc("sso-admin")

        listado = admin.get("/api/usuarios/")
        creada = admin.post("/api/usuarios/", {
            "username": "colaborador-nuevo",
            "email": "persona@example.test",
            "external_id": "sso-persona-nueva",
            "rol": "COLABORADOR",
            "empleado": self.otro_empleado.pk,
        }, format="json")

        self.assertEqual(listado.status_code, 200)
        self.assertEqual(creada.status_code, 201)
        cuenta = UsuarioGesDoc.objects.get(pk=creada.data["id"])
        self.assertFalse(cuenta.has_usable_password())

        actualizada = admin.patch(
            f"/api/usuarios/{cuenta.pk}/",
            {"rol": "RRHH", "empleado": None},
            format="json",
        )
        eliminada = admin.delete(f"/api/usuarios/{cuenta.pk}/")

        self.assertEqual(actualizada.status_code, 200)
        self.assertEqual(actualizada.data["rol"], "RRHH")
        self.assertEqual(eliminada.status_code, 204)
        self.assertFalse(UsuarioGesDoc.objects.filter(pk=cuenta.pk).exists())

    def test_solo_admin_puede_listar_cuentas_y_no_puede_eliminarse(self):
        colaborador = self.cliente_oidc("sso-ana")
        rrhh = self.cliente_oidc("sso-rrhh")
        admin = self.cliente_oidc("sso-admin")

        self.assertEqual(colaborador.get("/api/usuarios/").status_code, 403)
        self.assertEqual(rrhh.get("/api/usuarios/").status_code, 403)
        self.assertEqual(admin.delete(f"/api/usuarios/{self.admin.pk}/").status_code, 400)

    def test_admin_no_puede_desactivar_al_ultimo_administrador(self):
        admin = self.cliente_oidc("sso-admin")

        response = admin.patch(
            f"/api/usuarios/{self.admin.pk}/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_colaborador_solo_consulta_su_ficha_y_no_ve_otras(self):
        client = self.cliente_oidc("sso-ana")

        listado = client.get("/api/empleados/")
        otro = client.get(f"/api/empleados/{self.otro_empleado.pk}/")
        archivo_empresa = client.get("/api/documentos-empresa/")

        self.assertEqual(listado.status_code, 200)
        self.assertEqual([item["id"] for item in listado.data], [self.empleado.pk])
        self.assertEqual(listado.data[0]["rol_gesdoc"], "COLABORADOR")
        self.assertEqual(otro.status_code, 404)
        self.assertEqual(archivo_empresa.status_code, 403)

    def test_aprobacion_de_cambio_de_talla_actualiza_ficha(self):
        colaborador = self.cliente_oidc("sso-ana")
        creada = colaborador.post("/api/dotacion/solicitudes/", {
            "tipo_solicitud": SolicitudDotacion.Tipo.CAMBIO_TALLA,
            "talla_camisa_solicitada": "L",
            "observacion": "Cambio de talla",
        }, format="json")
        self.assertEqual(creada.status_code, 201)
        self.assertTrue(Notificacion.objects.filter(
            usuario=self.admin, clave_evento=f"solicitud:{creada.data['id']}:creada"
        ).exists())

        rrhh = self.cliente_oidc("sso-rrhh")
        aprobada = rrhh.patch(
            f"/api/dotacion/solicitudes/{creada.data['id']}/",
            {"estado": SolicitudDotacion.Estado.APROBADA},
            format="json",
        )

        self.assertEqual(aprobada.status_code, 200)
        self.assertTrue(Notificacion.objects.filter(
            usuario=self.colaborador,
            clave_evento=f"solicitud:{creada.data['id']}:resuelta:APROBADA",
        ).exists())
        self.empleado.refresh_from_db()
        self.assertEqual(self.empleado.talla_camisa, "L")
        self.assertEqual(self.empleado.talla_pantalon, "10")

    def test_rechazo_de_solicitud_exige_y_guarda_nota(self):
        creada = self.cliente_oidc("sso-ana").post("/api/dotacion/solicitudes/", {
            "tipo_solicitud": SolicitudDotacion.Tipo.DOTACION,
            "detalle": "Casco de seguridad",
        }, format="json")
        self.assertEqual(creada.status_code, 201)
        rrhh = self.cliente_oidc("sso-rrhh")
        url = f"/api/dotacion/solicitudes/{creada.data['id']}/"

        sin_nota = rrhh.patch(
            url, {"estado": SolicitudDotacion.Estado.RECHAZADA, "respuesta": "  "}, format="json"
        )
        self.assertEqual(sin_nota.status_code, 400)
        self.assertIn("respuesta", sin_nota.data)

        rechazada = rrhh.patch(
            url,
            {"estado": SolicitudDotacion.Estado.RECHAZADA, "respuesta": "No hay disponibilidad."},
            format="json",
        )

        self.assertEqual(rechazada.status_code, 200)
        self.assertEqual(rechazada.data["respuesta"], "No hay disponibilidad.")
        self.assertEqual(
            SolicitudDotacion.objects.get(pk=creada.data["id"]).respuesta,
            "No hay disponibilidad.",
        )

    def test_descarga_de_documento_es_privada_por_empleado(self):
        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                propio = DocumentoEmpleado.objects.create(
                    empleado=self.empleado,
                    tipo_documento="Certificado",
                    titulo="Mi certificado",
                    archivo=ContentFile(b"contenido propio", name="propio.pdf"),
                )
                ajeno = DocumentoEmpleado.objects.create(
                    empleado=self.otro_empleado,
                    tipo_documento="Certificado",
                    titulo="Certificado ajeno",
                    archivo=ContentFile(b"contenido ajeno", name="ajeno.pdf"),
                )
                client = self.cliente_oidc("sso-ana")

                listado = client.get("/api/documentos-empleado/")
                descarga_propia = client.get(f"/api/documentos-empleado/{propio.pk}/archivo/")
                descarga_ajena = client.get(f"/api/documentos-empleado/{ajeno.pk}/archivo/")

                try:
                    self.assertEqual(listado.status_code, 200)
                    self.assertEqual(len(listado.data), 1)
                    self.assertTrue(listado.data[0]["archivo"].endswith(f"/{propio.pk}/archivo/"))
                    self.assertEqual(descarga_propia.status_code, 200)
                    self.assertIn("attachment", descarga_propia["Content-Disposition"])
                    self.assertEqual(descarga_propia["Cache-Control"], "private, no-store")
                    self.assertEqual(descarga_propia["X-Content-Type-Options"], "nosniff")
                    self.assertEqual(descarga_ajena.status_code, 404)
                finally:
                    descarga_propia.close()

    def test_caida_de_userinfo_no_se_presenta_como_sesion_expirada(self):
        self.mock_get.side_effect = Timeout
        response = self.cliente_oidc("sso-ana").get("/api/me/")
        self.assertEqual(response.status_code, 503)
