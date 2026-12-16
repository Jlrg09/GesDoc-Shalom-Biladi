from datetime import timedelta

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from auth_usuarios.models import Notificacion, UsuarioGesDoc
from auth_usuarios.tasks import enviar_notificaciones_pendientes, generar_alertas_vencimiento
from contratos.models import Contrato
from dotacion.models import EntregaDotacion
from dotacion.serializers import EntregaDotacionSerializer
from empleados.models import Empleado
from empresas.models import Empresa


class NotificacionesTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Obra Norte", nit="900123456", tipo="Obra")
        self.empleado = Empleado.objects.create(
            empresa_asignada=self.empresa,
            tipo_documento="CC",
            numero_documento="1001",
            nombres="Ana",
            apellidos="Prueba",
        )
        self.admin = UsuarioGesDoc.objects.create_user(
            username="admin", external_id="notificaciones-admin", rol="ADMIN",
            email="admin@example.test",
        )
        self.rrhh = UsuarioGesDoc.objects.create_user(
            username="rrhh", external_id="notificaciones-rrhh", rol="RRHH",
            email="rrhh@example.test",
        )
        self.colaborador = UsuarioGesDoc.objects.create_user(
            username="ana", external_id="notificaciones-ana", rol="COLABORADOR",
            empleado=self.empleado, email="ana@example.test",
        )
        self.otro = UsuarioGesDoc.objects.create_user(
            username="otro", external_id="notificaciones-otro", rol="COLABORADOR",
            email="otro@example.test",
        )

    def test_expiry_task_notifies_managers_and_owner_once_per_threshold(self):
        fecha_fin = timezone.localdate() + timedelta(days=30)
        Contrato.objects.create(
            empleado=self.empleado,
            tipo_contrato="Término fijo",
            fecha_inicio=timezone.localdate() - timedelta(days=30),
            fecha_fin=fecha_fin,
            salario="1000000.00",
            archivo_contrato="contratos/contrato.pdf",
        )

        self.assertEqual(generar_alertas_vencimiento(), 3)
        self.assertEqual(generar_alertas_vencimiento(), 0)
        self.assertEqual(Notificacion.objects.count(), 3)
        self.assertEqual(
            set(Notificacion.objects.values_list("usuario_id", flat=True)),
            {self.admin.pk, self.rrhh.pk, self.colaborador.pk},
        )

    def test_delivery_expiry_is_calculated_from_per_item_validity(self):
        EntregaDotacion.objects.create(
            empleado=self.empleado,
            fecha=timezone.localdate(),
            item="Botas de seguridad",
            vigencia_dias=30,
            registrado_por=self.admin,
        )

        entrega = EntregaDotacion.objects.get(item="Botas de seguridad")
        self.assertEqual(
            EntregaDotacionSerializer(entrega).data["fecha_vencimiento"],
            (timezone.localdate() + timedelta(days=30)).isoformat(),
        )
        self.assertEqual(generar_alertas_vencimiento(), 3)
        self.assertEqual(
            Notificacion.objects.filter(clave_evento__contains="dotacion").count(), 3
        )

    def test_notification_api_only_lists_and_updates_current_users_items(self):
        notification = Notificacion.objects.create(
            usuario=self.admin,
            clave_evento="contrato:1:30",
            categoria=Notificacion.Categoria.VENCIMIENTO,
            titulo="Contrato próximo a vencer",
            mensaje="Vence en 30 días.",
            url="#inicio",
        )
        client = APIClient()
        client.force_authenticate(user=self.admin)

        response = client.get("/api/notificaciones/")
        marked = client.post(f"/api/notificaciones/{notification.pk}/leer/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["unread_count"], 1)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(marked.status_code, 200)
        self.assertIsNotNone(marked.data["leida_en"])

        client.force_authenticate(user=self.rrhh)
        self.assertEqual(client.get("/api/notificaciones/").data["results"], [])
        self.assertEqual(client.post(f"/api/notificaciones/{notification.pk}/leer/").status_code, 404)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST="smtp.example.test",
        DEFAULT_FROM_EMAIL="gesdoc@example.test",
        NOTIFICATION_APP_URL="https://gesdoc.example.test",
    )
    def test_email_sender_tracks_delivery_and_does_not_send_twice(self):
        Notificacion.objects.create(
            usuario=self.admin,
            clave_evento="contrato:1:15",
            categoria=Notificacion.Categoria.VENCIMIENTO,
            titulo="Contrato próximo a vencer",
            mensaje="Vence en 15 días.",
            url="#inicio",
        )

        self.assertEqual(enviar_notificaciones_pendientes(), 1)
        self.assertEqual(enviar_notificaciones_pendientes(), 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["admin@example.test"])
        self.assertIn("https://gesdoc.example.test/#inicio", mail.outbox[0].body)
        self.assertIsNotNone(Notificacion.objects.get().email_enviado_en)
