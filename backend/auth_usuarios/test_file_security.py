import zipfile
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from rest_framework import serializers

from auth_usuarios.file_security import AntivirusUnavailable, scan_upload, validate_upload_content
from documentos.serializers import DocumentoEmpleadoSerializer


class UploadSecurityTests(SimpleTestCase):
    def employee_document(self, upload):
        return {
            "archivo": upload,
            "tipo_documento": "Cédula",
            "titulo": "Identificación",
            "empleado": SimpleNamespace(nombres="Ana María", apellidos="Pérez"),
        }

    @patch("auth_usuarios.fields.scan_upload")
    def test_document_upload_uses_clean_type_employee_date_filename(self, scan):
        upload = SimpleUploadedFile("identidad.PDF", b"%PDF-1.7\n", content_type="application/pdf")
        serializer = DocumentoEmpleadoSerializer()

        validated = serializer.validate(self.employee_document(upload))

        self.assertRegex(
            validated["archivo"].name,
            r"^cedula_ana_maria_perez_\d{4}-\d{2}-\d{2}_[a-f0-9]{8}\.pdf$",
        )
        scan.assert_called_once_with(upload)

    def test_rejects_file_with_mismatched_extension_and_signature(self):
        upload = SimpleUploadedFile("documento.pdf", b"MZ executable")

        with self.assertRaises(serializers.ValidationError):
            validate_upload_content(upload)

    @override_settings(MAX_FILE_UPLOAD_SIZE_MB=1)
    def test_rejects_upload_larger_than_configured_limit(self):
        upload = SimpleUploadedFile("documento.pdf", b"%PDF-" + b"x" * (1024 * 1024))

        with self.assertRaises(serializers.ValidationError):
            validate_upload_content(upload)

    @patch("auth_usuarios.file_security.socket.create_connection")
    def test_scan_streams_content_to_clamav_and_rewinds_file(self, create_connection):
        upload = SimpleUploadedFile("documento.pdf", b"%PDF-1.7\ncontenido")
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.recv.return_value = b"stream: OK\0"
        create_connection.return_value = connection

        scan_upload(upload)

        sent = b"".join(call.args[0] for call in connection.sendall.call_args_list)
        self.assertTrue(sent.startswith(b"zINSTREAM\0"))
        self.assertIn(b"%PDF-1.7\ncontenido", sent)
        self.assertEqual(upload.tell(), 0)

    @patch("auth_usuarios.file_security.socket.create_connection")
    def test_rejects_file_flagged_by_clamav(self, create_connection):
        upload = SimpleUploadedFile("infectado.pdf", b"%PDF-1.7\n")
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.recv.return_value = b"stream: Eicar-Test-Signature FOUND\0"
        create_connection.return_value = connection

        with self.assertRaises(serializers.ValidationError):
            scan_upload(upload)

    @patch("auth_usuarios.file_security.socket.create_connection", side_effect=OSError("offline"))
    def test_blocks_upload_when_clamav_is_unavailable(self, create_connection):
        upload = SimpleUploadedFile("documento.pdf", b"%PDF-1.7\n")

        with self.assertRaises(AntivirusUnavailable):
            scan_upload(upload)

        self.assertEqual(upload.tell(), 0)

    def test_accepts_valid_docx_container_without_macros(self):
        content = BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("word/document.xml", "<document/>")
        upload = SimpleUploadedFile("contrato.docx", content.getvalue())

        validate_upload_content(upload)

