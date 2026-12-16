from django.urls import include, path
from rest_framework.routers import DefaultRouter
from auth_usuarios.views import (
    MeView, DashboardView, CsrfView, NotificacionViewSet,
    RegistroActividadViewSet, UsuarioGesDocAdminViewSet,
)
from empresas.views import EmpresaViewSet
from empleados.views import EmpleadoViewSet
from contratos.views import ContratoViewSet
from documentos.views import DocumentoEmpleadoViewSet, DocumentoEmpresaViewSet
from seguridad_social.views import PlanillaViewSet
from dotacion.views import EntregaDotacionViewSet, SolicitudDotacionViewSet
from integraciones_comerciales.views import (
    ComercialResourceView,
    PostulacionCvView,
    ProyectoComercialViewSet,
    VacanteComercialViewSet,
)

router = DefaultRouter()
router.register("empresas", EmpresaViewSet, basename="empresa")
router.register("empleados", EmpleadoViewSet, basename="empleado")
router.register("contratos", ContratoViewSet, basename="contrato")
router.register("documentos-empleado", DocumentoEmpleadoViewSet, basename="documento-empleado")
router.register("documentos-empresa", DocumentoEmpresaViewSet, basename="documento-empresa")
router.register("planillas", PlanillaViewSet, basename="planilla")
router.register("dotacion/entregas", EntregaDotacionViewSet, basename="entrega-dotacion")
router.register("dotacion/solicitudes", SolicitudDotacionViewSet, basename="solicitud-dotacion")
router.register("actividad", RegistroActividadViewSet, basename="actividad")
router.register("notificaciones", NotificacionViewSet, basename="notificacion")
router.register("usuarios", UsuarioGesDocAdminViewSet, basename="usuario-gesdoc")
router.register("comercial/local/jobs", VacanteComercialViewSet, basename="comercial-local-job")
router.register("comercial/local/projects", ProyectoComercialViewSet, basename="comercial-local-project")

urlpatterns = [
    path("api/me/", MeView.as_view(), name="me"),
    path("api/csrf/", CsrfView.as_view(), name="csrf"),
    path("api/dashboard/", DashboardView.as_view(), name="dashboard"),
    path("api/comercial/audit/", ComercialResourceView.as_view(), {"resource": "audit"}),
    path("api/comercial/quotes/", ComercialResourceView.as_view(), {"resource": "quotes"}),
    path("api/comercial/quotes/<int:resource_id>/", ComercialResourceView.as_view(), {"resource": "quotes"}),
    path("api/comercial/applications/", ComercialResourceView.as_view(), {"resource": "applications"}),
    path("api/comercial/applications/<int:application_id>/cv/", PostulacionCvView.as_view()),
    path("api/comercial/applications/<int:resource_id>/", ComercialResourceView.as_view(), {"resource": "applications"}),
    path("api/comercial/jobs/", ComercialResourceView.as_view(), {"resource": "jobs"}),
    path("api/comercial/jobs/<int:resource_id>/", ComercialResourceView.as_view(), {"resource": "jobs"}),
    path("api/comercial/projects/", ComercialResourceView.as_view(), {"resource": "projects"}),
    path("api/comercial/projects/<int:resource_id>/", ComercialResourceView.as_view(), {"resource": "projects"}),
    path("api/", include(router.urls)),
]
