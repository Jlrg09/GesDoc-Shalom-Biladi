import json
from io import StringIO
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django_redis.exceptions import ConnectionInterrupted
from rest_framework.test import APIClient

from auth_usuarios.models import UsuarioGesDoc
from integraciones_comerciales.client import ShalomBiladiApiError
from integraciones_comerciales.models import ProyectoComercial, VacanteComercial
from services.traductor import ErrorTraductor, TraductorService


@override_settings(
    SHALOM_BILADI_API_BASE_URL="https://shalom.example.test/api.php",
    SHALOM_BILADI_API_TOKEN="server-side-test-token",
    DEBUG=False,
    CACHES={
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
        "translation": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    },
)
class IntegracionShalomBiladiTests(TestCase):
    def setUp(self):
        self.admin = UsuarioGesDoc.objects.create_user(
            username="admin-api", external_id="sso-admin-api", rol="ADMIN"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    @staticmethod
    def upstream_response(status=200, data=None, content=None):
        response = Mock()
        response.status_code = status
        response.content = content if content is not None else json.dumps(data or {}).encode()
        response.json.return_value = data or {}
        response.headers = {}
        return response

    @patch("integraciones_comerciales.client.requests.request")
    def test_error_de_autenticacion_externo_no_cierra_sesion_gesdoc(self, request):
        request.return_value = self.upstream_response(
            401, {"detail": "token externo inválido", "token": "server-side-test-token"}
        )

        response = self.client.get("/api/comercial/quotes/")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.data["upstream_status"], 401)
        self.assertNotIn("server-side-test-token", json.dumps(response.data))
        self.assertNotIn("token externo inválido", json.dumps(response.data))

    @patch("integraciones_comerciales.client.requests.request")
    def test_lista_vacantes_reenvia_filtros_paginacion_y_token_desde_backend(self, request):
        request.return_value = self.upstream_response(
            data={"data": [{"id": 12}], "limit": 20, "offset": 40, "total": 61}
        )

        response = self.client.get(
            "/api/comercial/jobs/?area=Acabados&limit=20&offset=40"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total"], 61)
        self.assertEqual(
            request.call_args.kwargs["params"],
            {"resource": "jobs", "limit": 20, "offset": 40, "area": "Acabados"},
        )
        self.assertEqual(
            request.call_args.kwargs["headers"]["Authorization"],
            "Bearer server-side-test-token",
        )

    @patch("integraciones_comerciales.client.requests.request")
    def test_lista_proyectos_y_auditoria_reenvia_filtros(self, request):
        request.return_value = self.upstream_response(
            data={"data": [], "limit": 10, "offset": 0, "total": 0}
        )

        projects = self.client.get(
            "/api/comercial/projects/?category=Drywall&status=Finalizada&limit=10"
        )
        audit = self.client.get(
            "/api/comercial/audit/?entity_type=job&entity_id=17&limit=25&offset=50"
        )

        self.assertEqual(projects.status_code, 200)
        self.assertEqual(request.call_args_list[0].kwargs["params"], {
            "resource": "projects",
            "limit": 10,
            "offset": 0,
            "category": "Drywall",
            "status": "Finalizada",
        })
        self.assertEqual(audit.status_code, 200)
        self.assertEqual(request.call_args_list[1].kwargs["params"], {
            "resource": "audit",
            "limit": 25,
            "offset": 50,
            "entity_type": "job",
            "entity_id": 17,
        })

    @patch("integraciones_comerciales.client.requests.request")
    def test_paginacion_admite_limites_minimo_y_maximo(self, request):
        request.return_value = self.upstream_response(
            data={"data": [], "limit": 1, "offset": 0, "total": 0}
        )

        minimum = self.client.get("/api/comercial/quotes/?limit=1")
        maximum = self.client.get("/api/comercial/applications/?limit=100")

        self.assertEqual(minimum.status_code, 200)
        self.assertEqual(maximum.status_code, 200)
        self.assertEqual(request.call_args_list[0].kwargs["params"]["limit"], 1)
        self.assertEqual(request.call_args_list[1].kwargs["params"]["limit"], 100)

    @patch("integraciones_comerciales.client.requests.request")
    def test_crea_vacante_remota_con_campos_traducidos(self, request):
        request.return_value = self.upstream_response(
            201, {"id": 123, "status": "open"}
        )
        languages = {"es": "es", "en": "en", "pt": "pt", "fr": "fr"}
        payload = {
            "area": "Acabados",
            "location": "Santa Marta",
            "title": {language: f"Instalador {suffix}" for language, suffix in languages.items()},
            "requirements": {
                language: f"Experiencia {suffix}" for language, suffix in languages.items()
            },
            "contract_type": {
                language: f"Término fijo {suffix}" for language, suffix in languages.items()
            },
        }

        response = self.client.post(
            "/api/comercial/jobs/", payload, format="json"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, {"id": 123, "status": "open"})
        self.assertEqual(request.call_args.kwargs["json"], payload)

    def test_completa_traducciones_espanolas_antes_de_publicar(self):
        def translate(text, source, targets):
            return {language: f"{text} ({language})" for language in targets}

        payload = {
            "area": "Acabados",
            "location": "Santa Marta",
            "title": {"es": "Instalador"},
            "requirements": {"es": "Experiencia requerida"},
            "contract_type": {
                "es": "Término fijo",
                "en": "Fixed-term",
                "pt": "Prazo determinado",
                "fr": "CDD",
            },
        }
        with (
            patch("integraciones_comerciales.views.TraductorService.traducir", side_effect=translate),
            patch(
                "integraciones_comerciales.client.requests.request",
                return_value=self.upstream_response(201, {"id": 19, "status": "open"}),
            ) as request,
        ):
            response = self.client.post(
                "/api/comercial/jobs/", payload, format="json"
            )

        self.assertEqual(response.status_code, 201)
        published = request.call_args.kwargs["json"]
        self.assertEqual(set(published["title"]), {"es", "en", "pt", "fr"})
        self.assertEqual(published["title"]["en"], "Instalador (en)")
        self.assertEqual(set(published["contract_type"]), {"es", "en", "pt", "fr"})

    def test_crea_proyecto_y_completa_todos_los_campos_traducibles(self):
        def translate(text, source, targets):
            return {language: f"{text} ({language})" for language in targets}

        payload = {
            "category": "Drywall",
            "status": "Finalizada",
            "location": "Santa Marta",
            "year": 2026,
            "area": {"es": "500 m²"},
            "norm": {"es": "NTC"},
            "title": {"es": "Proyecto nuevo"},
            "short": {"es": "Resumen"},
            "scope": {"es": "Alcance"},
        }
        with (
            patch("integraciones_comerciales.views.TraductorService.traducir", side_effect=translate),
            patch(
                "integraciones_comerciales.client.requests.request",
                return_value=self.upstream_response(
                    201, {"id": 29, "visibility": "published"}
                ),
            ) as request,
        ):
            response = self.client.post(
                "/api/comercial/projects/", payload, format="json"
            )

        self.assertEqual(response.status_code, 201)
        published = request.call_args.kwargs["json"]
        self.assertEqual(published["year"], 2026)
        self.assertNotIn("visibility", published)
        for field in ("area", "norm", "title", "short", "scope"):
            self.assertEqual(set(published[field]), {"es", "en", "pt", "fr"})

    def test_patch_de_vacante_y_proyecto_reenvia_solo_campos_permitidos(self):
        def translate(text, source, targets):
            return {language: f"{text} ({language})" for language in targets}

        with (
            patch("integraciones_comerciales.views.TraductorService.traducir", side_effect=translate),
            patch(
                "integraciones_comerciales.client.requests.request",
                side_effect=[
                    self.upstream_response(
                        200, {"success": True, "id": 21, "status": "open"}
                    ),
                    self.upstream_response(
                        200, {"success": True, "id": 22, "visibility": "published"}
                    ),
                ],
            ) as request,
        ):
            job = self.client.patch(
                "/api/comercial/jobs/21/",
                {"location": "Santa Marta", "title": {"es": "Instalador nuevo"}},
                format="json",
            )
            project = self.client.patch(
                "/api/comercial/projects/22/",
                {"year": 2025, "status": "En ejecución"},
                format="json",
            )

        self.assertEqual(job.status_code, 200)
        self.assertEqual(project.status_code, 200)
        self.assertEqual(request.call_args_list[0].kwargs["json"]["location"], "Santa Marta")
        self.assertEqual(
            set(request.call_args_list[0].kwargs["json"]["title"]),
            {"es", "en", "pt", "fr"},
        )
        self.assertEqual(request.call_args_list[1].kwargs["json"], {
            "year": 2025,
            "status": "En ejecución",
        })

    def test_error_de_traduccion_no_publica_ni_finge_creacion_exitosa(self):
        with (
            patch(
                "integraciones_comerciales.views.TraductorService.traducir",
                side_effect=ErrorTraductor("proveedor no disponible"),
            ),
            patch("integraciones_comerciales.client.requests.request") as request,
        ):
            response = self.client.post(
                "/api/comercial/jobs/",
                {
                    "area": "Acabados",
                    "location": "Santa Marta",
                    "title": {"es": "Instalador"},
                    "requirements": {"es": "Experiencia requerida"},
                    "contract_type": {
                        "es": "Término fijo",
                        "en": "Fixed-term",
                        "pt": "Prazo determinado",
                        "fr": "CDD",
                    },
                },
                format="json",
            )

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("proveedor no disponible", json.dumps(response.data))
        request.assert_not_called()

    @patch("integraciones_comerciales.client.requests.request")
    def test_actualiza_cierra_y_archiva_registros_remotos(self, request):
        request.side_effect = [
            self.upstream_response(200, {"success": True, "id": 12, "status": "closed"}),
            self.upstream_response(
                200, {"success": True, "id": 34, "visibility": "archived"}
            ),
            self.upstream_response(200, {"success": True, "id": 12, "status": "open"}),
            self.upstream_response(
                200, {"success": True, "id": 34, "visibility": "published"}
            ),
        ]

        closed = self.client.patch(
            "/api/comercial/jobs/12/", {"status": "closed"}, format="json"
        )
        archived = self.client.delete("/api/comercial/projects/34/")
        reopened = self.client.patch(
            "/api/comercial/jobs/12/", {"status": "open"}, format="json"
        )
        restored = self.client.patch(
            "/api/comercial/projects/34/", {"visibility": "published"}, format="json"
        )

        self.assertEqual(closed.status_code, 200)
        self.assertEqual(closed.data["status"], "closed")
        self.assertEqual(archived.status_code, 200)
        self.assertEqual(archived.data["visibility"], "archived")
        self.assertEqual(reopened.data["status"], "open")
        self.assertEqual(restored.data["visibility"], "published")
        self.assertEqual(request.call_args_list[0].kwargs["params"], {
            "resource": "jobs", "id": 12,
        })
        self.assertEqual(request.call_args_list[1].kwargs["params"], {
            "resource": "projects", "id": 34,
        })

    @patch("integraciones_comerciales.client.requests.request")
    def test_filtros_invalidos_y_traducciones_incompletas_no_llaman_la_api(self, request):
        invalid_filter = self.client.get(
            "/api/comercial/projects/?category=Otra"
        )
        invalid_payload = self.client.post(
            "/api/comercial/jobs/",
            {
                "area": "Acabados",
                "location": "Santa Marta",
                "title": {"en": "Installer"},
                "requirements": {"es": "Experiencia"},
                "contract_type": {"es": "Término fijo"},
            },
            format="json",
        )

        self.assertEqual(invalid_filter.status_code, 400)
        self.assertEqual(invalid_payload.status_code, 400)
        request.assert_not_called()

    @patch("integraciones_comerciales.client.requests.request")
    def test_anio_de_proyecto_acepta_limites_y_rechaza_fuera_de_rango(self, request):
        request.side_effect = [
            self.upstream_response(200, {"success": True, "id": 31}),
            self.upstream_response(200, {"success": True, "id": 31}),
        ]

        lower = self.client.patch(
            "/api/comercial/projects/31/", {"year": 1900}, format="json"
        )
        upper = self.client.patch(
            "/api/comercial/projects/31/", {"year": 2100}, format="json"
        )
        too_early = self.client.patch(
            "/api/comercial/projects/31/", {"year": 1899}, format="json"
        )
        too_late = self.client.patch(
            "/api/comercial/projects/31/", {"year": 2101}, format="json"
        )

        self.assertEqual((lower.status_code, upper.status_code), (200, 200))
        self.assertEqual((too_early.status_code, too_late.status_code), (400, 400))
        self.assertEqual(request.call_count, 2)

    @patch("integraciones_comerciales.client.requests.request")
    def test_api_remota_405_se_presenta_como_error_no_exitoso(self, request):
        request.return_value = self.upstream_response(405, {"detail": "método inválido"})

        response = self.client.delete("/api/comercial/jobs/12/")

        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.data["upstream_status"], 405)

    def test_recursos_comerciales_requieren_rol_autorizado_en_gesdoc(self):
        response = APIClient().get("/api/comercial/jobs/")

        self.assertEqual(response.status_code, 401)

    @patch("integraciones_comerciales.client.requests.request")
    def test_estados_de_cotizaciones_y_postulaciones_se_actualizan(self, request):
        request.return_value = self.upstream_response(
            200, {"success": True, "id": 8, "status": "in_progress"}
        )

        quote = self.client.patch(
            "/api/comercial/quotes/8/", {"status": "in_progress"}, format="json"
        )
        application = self.client.patch(
            "/api/comercial/applications/9/",
            {"status": "reviewing"},
            format="json",
        )

        self.assertEqual(quote.status_code, 200)
        self.assertEqual(application.status_code, 200)
        self.assertEqual(request.call_args_list[0].kwargs["json"], {
            "status": "in_progress",
        })
        self.assertEqual(request.call_args_list[1].kwargs["json"], {
            "status": "reviewing",
        })

    @patch(
        "integraciones_comerciales.management.commands.import_commercial_catalog."
        "ShalomBiladiClient.request"
    )
    def test_importa_catalogo_existente_sin_duplicar_ni_sobrescribir(self, request):
        languages = {"es": "es", "en": "en", "pt": "pt", "fr": "fr"}
        remote_job = {
            "id": 101,
            "area": "Acabados",
            "location": "Santa Marta",
            "title": {key: f"Instalador {value}" for key, value in languages.items()},
            "reqs": {key: f"Experiencia {value}" for key, value in languages.items()},
            "contract": {key: f"Fijo {value}" for key, value in languages.items()},
            "status": "open",
        }
        remote_project = {
            "id": 202,
            "category": "Drywall",
            "status": "Finalizada",
            "location": "Santa Marta",
            "area": {key: f"500 m2 {value}" for key, value in languages.items()},
            "norm": {key: f"NTC {value}" for key, value in languages.items()},
            "year": 2026,
            "title": {key: f"Proyecto {value}" for key, value in languages.items()},
            "short": {key: f"Resumen {value}" for key, value in languages.items()},
            "scope": {key: f"Alcance {value}" for key, value in languages.items()},
            "visibility": "published",
        }

        def upstream_request(method, params, payload=None):
            records = {
                "jobs": [remote_job],
                "projects": [remote_project],
            }[params["resource"]]
            page = records if params["offset"] == 0 else []
            return 200, {"data": page, "limit": 100, "offset": params["offset"]}

        request.side_effect = upstream_request
        call_command("import_commercial_catalog", stdout=StringIO())

        job = VacanteComercial.objects.get(api_source_id=101)
        project = ProyectoComercial.objects.get(api_source_id=202)
        job.title["es"] = "Título editado manualmente"
        job.save(update_fields=["title"])

        call_command("import_commercial_catalog", stdout=StringIO())

        self.assertEqual(VacanteComercial.objects.count(), 1)
        self.assertEqual(ProyectoComercial.objects.count(), 1)
        self.assertEqual(job.__class__.objects.get(pk=job.pk).title["es"], "Título editado manualmente")
        self.assertEqual(project.title["fr"], "Proyecto fr")

    @override_settings(
        TRANSLATION_PROVIDER_URL="http://host.docker.internal:11434/api/chat",
        TRANSLATION_MODEL="qwen3:1.7b",
    )
    @patch("services.traductor.requests.post")
    def test_traductor_acepta_ollama_local_desde_docker(self, post):
        response = Mock()
        response.json.return_value = {
            "message": {"content": json.dumps({"en": "Installer"})}
        }
        post.return_value = response

        result = TraductorService()._consultar_proveedor("Instalador", "es", ["en"])

        self.assertEqual(result, {"en": "Installer"})
        post.assert_called_once()

    @override_settings(TRANSLATION_PROVIDER_URL="http://example.test/api/chat")
    def test_traductor_rechaza_proveedor_remoto(self):
        with self.assertRaises(ErrorTraductor):
            TraductorService()._consultar_proveedor("Instalador", "es", ["en"])

    @patch("integraciones_comerciales.client.requests.request")
    def test_error_de_validacion_externo_se_expone_sin_reenviar_datos(self, request):
        request.return_value = self.upstream_response(
            422, {"detail": "payload inválido", "name": "Dato personal"}
        )

        response = self.client.patch(
            "/api/comercial/quotes/12/", {"status": "won"}, format="json"
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data["upstream_status"], 422)
        self.assertNotIn("Dato personal", json.dumps(response.data))

    @patch("integraciones_comerciales.client.requests.request")
    def test_codigos_de_error_externos_no_se_presentan_como_exitosos(self, request):
        for status in (400, 404, 413, 415, 503):
            with self.subTest(upstream_status=status):
                request.return_value = self.upstream_response(
                    status, {"detail": "respuesta externa confidencial"}
                )

                response = self.client.get("/api/comercial/quotes/")

                self.assertEqual(response.status_code, status)
                self.assertEqual(response.data["upstream_status"], status)
                self.assertNotIn(
                    "respuesta externa confidencial", json.dumps(response.data)
                )

    @patch("integraciones_comerciales.client.requests.request")
    def test_estado_no_valido_se_rechaza_antes_de_llamar_api(self, request):
        response = self.client.patch(
            "/api/comercial/quotes/12/",
            {"status": "closed"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        request.assert_not_called()

    @patch("integraciones_comerciales.client.requests.request")
    def test_limite_mayor_a_cien_se_rechaza_localmente(self, request):
        response = self.client.get("/api/comercial/applications/?limit=101")

        self.assertEqual(response.status_code, 400)
        request.assert_not_called()

    @patch("integraciones_comerciales.client.requests.request")
    def test_descarga_cv_se_entrega_como_pdf_privado(self, request):
        request.return_value = self.upstream_response(
            content=b"%PDF-1.7\ncontenido de prueba"
        )

        unauthorized = APIClient().get("/api/comercial/applications/7/cv/")
        response = self.client.get("/api/comercial/applications/7/cv/")

        self.assertEqual(unauthorized.status_code, 401)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response.content, b"%PDF-1.7\ncontenido de prueba")
        self.assertEqual(
            request.call_args.kwargs["params"],
            {"resource": "applications", "id": 7, "attachment": "cv"},
        )


@override_settings(
    TRANSLATION_BASE_LANGUAGE="es",
    TRANSLATION_ACTIVE_LANGUAGES=["es", "en", "fr"],
    TRANSLATION_TIMEOUT_SECONDS=1,
    TRANSLATION_CACHE_TIMEOUT=60,
    TRANSLATION_PROVIDER_URL="http://127.0.0.1:11434/api/chat",
    TRANSLATION_MODEL="qwen3:1.7b",
    CACHES={
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
        "translation": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    },
)
class ContenidoComercialTraducibleTests(TestCase):
    def setUp(self):
        self.admin = UsuarioGesDoc.objects.create_user(
            username="commercial-admin", external_id="sso-commercial-admin", rol="ADMIN"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def crear_vacante(self, **overrides):
        data = {
            "area": "Acabados",
            "location": "Santa Marta, Magdalena",
            "title": {"es": "Instalador"},
            "requirements": {"es": "Experiencia requerida"},
            "contract_type": {"es": "Término fijo"},
            "modo_traduccion": "inmediato",
        }
        data.update(overrides)
        return data

    def test_lectura_publica_solo_muestra_vacantes_abiertas_y_proyectos_publicados(self):
        VacanteComercial.objects.create(
            area="Acabados",
            location="Santa Marta",
            title={"es": "Abierta"},
            requirements={"es": "Experiencia"},
            contract_type={"es": "Fijo"},
            status="open",
        )
        VacanteComercial.objects.create(
            area="Limpieza",
            location="Santa Marta",
            title={"es": "Cerrada"},
            requirements={"es": "Experiencia"},
            contract_type={"es": "Fijo"},
            status="closed",
        )
        ProyectoComercial.objects.create(
            category="Drywall",
            status="Finalizada",
            location="Santa Marta",
            year=2026,
            title={"es": "Publicado"},
            visibility="published",
        )
        ProyectoComercial.objects.create(
            category="Pintura",
            status="Finalizada",
            location="Santa Marta",
            year=2025,
            title={"es": "Archivado"},
            visibility="archived",
        )

        jobs = APIClient().get("/api/comercial/local/jobs/")
        projects = APIClient().get("/api/comercial/local/projects/")

        self.assertEqual(jobs.status_code, 200)
        self.assertEqual(projects.status_code, 200)
        self.assertEqual([item["title"]["es"] for item in jobs.data["data"]], ["Abierta"])
        self.assertEqual([item["title"]["es"] for item in projects.data["data"]], ["Publicado"])

    def test_detalle_de_vacante_y_proyecto_requiere_rol_autorizado(self):
        job = VacanteComercial.objects.create(
            area="Acabados",
            location="Santa Marta",
            title={"es": "Instalador"},
            requirements={"es": "Experiencia"},
            contract_type={"es": "Fijo"},
        )
        project = ProyectoComercial.objects.create(
            category="Drywall",
            status="Finalizada",
            location="Santa Marta",
            year=2026,
            title={"es": "Proyecto"},
        )

        anonymous = APIClient()
        self.assertEqual(
            anonymous.get(f"/api/comercial/local/jobs/{job.pk}/").status_code, 401
        )
        self.assertEqual(
            anonymous.get(f"/api/comercial/local/projects/{project.pk}/").status_code, 401
        )

        self.assertEqual(
            self.client.get(f"/api/comercial/local/jobs/{job.pk}/").status_code, 200
        )
        self.assertEqual(
            self.client.get(f"/api/comercial/local/projects/{project.pk}/").status_code, 200
        )

    def test_creacion_se_guarda_si_falla_el_proveedor_y_marca_error(self):
        with patch(
            "integraciones_comerciales.traduccion.TraductorService.traducir",
            side_effect=ErrorTraductor("error sin texto sensible"),
        ):
            response = self.client.post(
                "/api/comercial/local/jobs/", self.crear_vacante(), format="json"
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(VacanteComercial.objects.count(), 1)
        self.assertEqual(response.data["estado_traduccion"], "ERROR")
        self.assertEqual(
            response.data["error_traduccion"],
            "El proveedor de traducción no está disponible.",
        )

    def test_traduce_campos_vacios_sin_sobrescribir_textos_manuales(self):
        with (
            patch(
                "integraciones_comerciales.traduccion.TraductorService.traducir",
                return_value={"pt": "Instalador", "fr": "Installateur"},
            ) as translate,
            patch(
                "integraciones_comerciales.traduccion.ShalomBiladiClient.request",
                return_value=(201, {"id": 987}),
            ) as publish,
        ):
            response = self.client.post(
                "/api/comercial/local/jobs/",
                self.crear_vacante(
                    title={"es": "Instalador", "en": "Manual title"},
                    requirements={
                        "es": "Experiencia requerida",
                        "en": "Manual requirement",
                    },
                    contract_type={"es": "Término fijo", "en": "Manual contract"},
                ),
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["title"]["en"], "Manual title")
        self.assertEqual(response.data["title"]["fr"], "Installateur")
        self.assertTrue(response.data["traducido_automaticamente"])
        self.assertEqual(response.data["estado_traduccion"], "COMPLETADO")
        self.assertTrue(translate.called)
        publish.assert_called_once()
        job = VacanteComercial.objects.get(pk=response.data["id"])
        self.assertEqual(job.api_source_id, 987)
        self.assertEqual(publish.call_args.args[1], {"resource": "jobs"})
        self.assertEqual(publish.call_args.args[2]["title"]["es"], "Instalador")

    def test_crea_vacante_con_espanol_y_encola_los_otros_idiomas(self):
        payload = {
            "area": "Acabados",
            "location": "Santa Marta",
            "title": {"es": "Instalador"},
            "requirements": {"es": "Experiencia requerida"},
            "contract_type": {"es": "Término fijo"},
            "idioma_base": "es",
            "auto_traducir": True,
            "modo_traduccion": "asincrono",
        }
        with (
            patch("integraciones_comerciales.tasks.traducir_registro_comercial.delay") as task,
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                "/api/comercial/local/jobs/", payload, format="json"
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["estado_traduccion"], "PENDIENTE")
        self.assertEqual(response.data["title"], {"es": "Instalador"})
        task.assert_called_once()

    @override_settings(TRANSLATION_ACTIVE_LANGUAGES=["es", "en", "pt", "fr"])
    def test_creacion_con_traducciones_completas_publica_vacante_y_proyecto(self):
        languages = {"es": "es", "en": "en", "pt": "pt", "fr": "fr"}
        translated = lambda text: {
            language: f"{text} {suffix}" for language, suffix in languages.items()
        }
        with (
            patch(
                "integraciones_comerciales.traduccion.TraductorService.traducir"
            ) as translate,
            patch(
                "integraciones_comerciales.traduccion.ShalomBiladiClient.request",
                side_effect=[(201, {"id": 990}), (201, {"id": 991})],
            ) as publish,
        ):
            job_response = self.client.post(
                "/api/comercial/local/jobs/",
                self.crear_vacante(
                    title=translated("Instalador"),
                    requirements=translated("Experiencia"),
                    contract_type=translated("Fijo"),
                ),
                format="json",
            )
            project_response = self.client.post(
                "/api/comercial/local/projects/",
                {
                    "category": "Drywall",
                    "status": "Finalizada",
                    "location": "Santa Marta",
                    "year": 2026,
                    "area": translated("500 m²"),
                    "norm": translated("NTC"),
                    "title": translated("Proyecto"),
                    "short": translated("Resumen"),
                    "scope": translated("Alcance"),
                },
                format="json",
            )

        self.assertEqual(job_response.status_code, 201)
        self.assertEqual(project_response.status_code, 201)
        self.assertEqual(VacanteComercial.objects.get(pk=job_response.data["id"]).api_source_id, 990)
        self.assertEqual(
            ProyectoComercial.objects.get(pk=project_response.data["id"]).api_source_id,
            991,
        )
        self.assertEqual(publish.call_args_list[0].args[1], {"resource": "jobs"})
        self.assertEqual(publish.call_args_list[1].args[1], {"resource": "projects"})
        self.assertFalse(translate.called)

    def test_auto_traducir_preserva_manual_y_actualiza_solo_traduccion_automatica(self):
        def translate(text, source, targets):
            return {language: f"{text}-{language}" for language in targets}

        with (
            patch(
                "integraciones_comerciales.traduccion.TraductorService.traducir",
                side_effect=translate,
            ),
            patch(
                "integraciones_comerciales.traduccion.ShalomBiladiClient.request",
                return_value=(201, {"id": 988}),
            ) as publish,
        ):
            created = self.client.post(
                "/api/comercial/local/jobs/", self.crear_vacante(), format="json"
            )
            updated = self.client.patch(
                f"/api/comercial/local/jobs/{created.data['id']}/",
                {
                    "title": {"en": "Manual title"},
                    "auto_traducir": True,
                    "modo_traduccion": "inmediato",
                },
                format="json",
            )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["title"]["en"], "Manual title")
        self.assertEqual(updated.data["title"]["fr"], "Instalador-fr")
        publish.assert_called_once()

    def test_traduccion_asincrona_guarda_pendiente_y_encola_tarea(self):
        with patch("integraciones_comerciales.tasks.traducir_registro_comercial.delay") as task:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    "/api/comercial/local/jobs/",
                    self.crear_vacante(modo_traduccion="asincrono"),
                    format="json",
                )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["estado_traduccion"], "PENDIENTE")
        task.assert_called_once()

    @override_settings(DEBUG=True)
    def test_entorno_local_traduce_en_linea_si_no_hay_redis(self):
        def translate(text, source, targets):
            return {language: f"{text}-{language}" for language in targets}

        with (
            patch(
                "integraciones_comerciales.tasks.traducir_registro_comercial.delay",
                side_effect=OSError("Redis unavailable"),
            ),
            patch(
                "integraciones_comerciales.traduccion.TraductorService.traducir",
                side_effect=translate,
            ),
            patch(
                "integraciones_comerciales.traduccion.ShalomBiladiClient.request",
                return_value=(201, {"id": 989}),
            ) as publish,
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                "/api/comercial/local/jobs/",
                self.crear_vacante(modo_traduccion="asincrono"),
                format="json",
            )

        job = VacanteComercial.objects.get(pk=response.data["id"])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(job.estado_traduccion, "COMPLETADO")
        self.assertEqual(job.title["en"], "Instalador-en")
        self.assertEqual(job.api_source_id, 989)
        publish.assert_called_once()

    def test_error_de_api_remota_no_se_marca_como_creacion_comercial_exitosa(self):
        def translate(text, source, targets):
            return {language: f"{text}-{language}" for language in targets}

        with (
            patch(
                "integraciones_comerciales.traduccion.TraductorService.traducir",
                side_effect=translate,
            ),
            patch(
                "integraciones_comerciales.traduccion.ShalomBiladiClient.request",
                side_effect=ShalomBiladiApiError(422),
            ),
        ):
            response = self.client.post(
                "/api/comercial/local/jobs/", self.crear_vacante(), format="json"
            )

        job = VacanteComercial.objects.get(pk=response.data["id"])
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(job.api_source_id)
        self.assertEqual(job.estado_traduccion, "ERROR")
        self.assertIn("base de datos comercial", job.error_traduccion)

    def test_disparo_de_traduccion_requiere_rol_autorizado(self):
        job = VacanteComercial.objects.create(
            area="Acabados",
            location="Santa Marta",
            title={"es": "Instalador"},
            requirements={"es": "Experiencia"},
            contract_type={"es": "Fijo"},
        )
        response = APIClient().post(
            f"/api/comercial/local/jobs/{job.pk}/traduccion/",
            {"modo_traduccion": "asincrono"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_headhunter_tiene_permisos_de_gestion_comercial(self):
        headhunter = UsuarioGesDoc(
            username="headhunter",
            external_id="sso-headhunter",
            rol="HEADHUNTER",
        )
        self.assertEqual(headhunter.rol_efectivo, "RRHH")

    @patch("services.traductor.requests.post")
    def test_traduce_aunque_redis_no_este_disponible(self, post):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "message": {"content": '{"en":"Installer"}'}
        }
        post.return_value = response
        redis_error = ConnectionInterrupted(Mock())

        translation_cache = Mock()
        translation_cache.get.side_effect = redis_error
        translation_cache.set.side_effect = redis_error
        with patch(
            "services.traductor._get_translation_cache",
            return_value=translation_cache,
        ):
            traducciones = TraductorService().traducir("Instalador", "es", ["en"])

        self.assertEqual(traducciones, {"en": "Installer"})

    @patch("services.traductor.requests.post")
    def test_configura_ollama_local_con_qwen_ligero_y_respuesta_json(self, post):
        english_response = Mock()
        english_response.raise_for_status.return_value = None
        english_response.json.return_value = {
            "message": {"content": '{"en":"Drywall installer"}'}
        }
        french_response = Mock()
        french_response.raise_for_status.return_value = None
        french_response.json.return_value = {
            "message": {"content": '{"fr":"Poseur de plaques de plâtre"}'}
        }
        post.side_effect = [english_response, french_response]

        traducciones = TraductorService().traducir(
            "Instalador de drywall", "es", ["en", "fr"]
        )

        self.assertEqual(
            traducciones,
            {"en": "Drywall installer", "fr": "Poseur de plaques de plâtre"},
        )
        self.assertEqual(post.call_count, 2)
        for request_call, language in zip(post.call_args_list, ("en", "fr")):
            request = request_call.kwargs
            self.assertEqual(
                request_call.args[0], "http://127.0.0.1:11434/api/chat"
            )
            self.assertEqual(request["json"]["model"], "qwen3:1.7b")
            self.assertEqual(request["json"]["format"]["required"], [language])
            self.assertEqual(
                request["json"]["format"]["properties"],
                {language: {"type": "string"}},
            )
            self.assertFalse(request["json"]["think"])
            self.assertFalse(request["json"]["stream"])
            self.assertNotIn("Authorization", request["headers"])
