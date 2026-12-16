import logging
import os
import re
import socket
import struct
import unicodedata
import uuid
import zipfile

from django.conf import settings
from django.http import FileResponse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException


logger = logging.getLogger(__name__)

ALLOWED_FILE_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".docx", ".xlsx"}
MAX_ARCHIVE_UNPACKED_SIZE = 100 * 1024 * 1024
CLAMAV_CHUNK_SIZE = 64 * 1024


class AntivirusUnavailable(APIException):
    status_code = 503
    default_detail = "El antivirus no está disponible. No se guardó el archivo; inténtalo más tarde."
    default_code = "antivirus_unavailable"


def _read_header(upload, length):
    upload.seek(0)
    header = upload.read(length)
    upload.seek(0)
    return header


def _validate_office_archive(upload, extension):
    required_member = "word/document.xml" if extension == ".docx" else "xl/workbook.xml"
    try:
        with zipfile.ZipFile(upload) as archive:
            members = archive.infolist()
            names = {member.filename.lower() for member in members}
            if (
                len(members) > 5000
                or "[content_types].xml" not in names
                or required_member not in names
                or any(member.flag_bits & 0x1 for member in members)
                or any(
                    name == "vbaproject.bin" or name.endswith("/vbaproject.bin")
                    for name in names
                )
                or sum(member.file_size for member in members) > MAX_ARCHIVE_UNPACKED_SIZE
            ):
                raise serializers.ValidationError(
                    "El documento de Office está dañado, contiene macros o supera el límite permitido."
                )
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile):
        raise serializers.ValidationError("El archivo no es un documento de Office válido.")
    finally:
        upload.seek(0)


def validate_upload_content(upload):
    extension = os.path.splitext(str(upload.name).replace("\\", "/").rsplit("/", 1)[-1])[1].lower()
    if extension not in ALLOWED_FILE_EXTENSIONS:
        raise serializers.ValidationError(
            "Formato no permitido. Usa PDF, JPG/JPEG, PNG, DOCX o XLSX."
        )

    max_size = settings.MAX_FILE_UPLOAD_SIZE_MB * 1024 * 1024
    if not upload.size or upload.size > max_size:
        raise serializers.ValidationError(
            f"El archivo está vacío o supera el límite de {settings.MAX_FILE_UPLOAD_SIZE_MB} MB."
        )

    header = _read_header(upload, 1024)
    if extension == ".pdf" and b"%PDF-" not in header:
        raise serializers.ValidationError("El contenido no corresponde a un archivo PDF.")
    if extension in {".jpg", ".jpeg"} and not header.startswith(b"\xff\xd8\xff"):
        raise serializers.ValidationError("El contenido no corresponde a una imagen JPEG.")
    if extension == ".png" and not header.startswith(b"\x89PNG\r\n\x1a\n"):
        raise serializers.ValidationError("El contenido no corresponde a una imagen PNG.")
    if extension in {".docx", ".xlsx"}:
        if not header.startswith(b"PK\x03\x04"):
            raise serializers.ValidationError("El contenido no corresponde a un documento de Office.")
        _validate_office_archive(upload, extension)


def scan_upload(upload):
    timeout = settings.CLAMAV_TIMEOUT_SECONDS
    response = bytearray()
    try:
        with socket.create_connection(
            (settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=timeout
        ) as connection:
            connection.settimeout(timeout)
            connection.sendall(b"zINSTREAM\0")
            upload.seek(0)
            while True:
                chunk = upload.read(CLAMAV_CHUNK_SIZE)
                if not chunk:
                    break
                connection.sendall(struct.pack("!I", len(chunk)))
                connection.sendall(chunk)
            connection.sendall(struct.pack("!I", 0))

            while not response.endswith(b"\0"):
                chunk = connection.recv(1024)
                if not chunk or len(response) + len(chunk) > 4096:
                    raise OSError("Respuesta inválida del servicio ClamAV.")
                response.extend(chunk)
    except OSError as error:
        logger.exception("No se pudo completar el escaneo ClamAV.")
        raise AntivirusUnavailable() from error
    finally:
        upload.seek(0)

    result = bytes(response[:-1]).decode("utf-8", errors="replace")
    if result.endswith(" FOUND"):
        logger.warning("ClamAV rechazó un archivo infectado.")
        raise serializers.ValidationError(
            "El antivirus detectó contenido malicioso. No se guardó el archivo."
        )
    if result != "stream: OK":
        logger.error("ClamAV devolvió un resultado de escaneo no válido.")
        raise AntivirusUnavailable(
            "El antivirus no pudo verificar el archivo. No se guardó; inténtalo más tarde."
        )


def _slug(value):
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_value).strip("_")
    return slug[:48] or "archivo"


def _upload_name_parts(serializer, attrs):
    instance = serializer.instance

    def value(field):
        if field in attrs:
            return attrs[field]
        return getattr(instance, field, None) if instance is not None else None

    employee = value("empleado")
    employee_name = " ".join(
        part for part in (
            getattr(employee, "nombres", ""),
            getattr(employee, "apellidos", ""),
        ) if part
    )
    file_type = value("tipo_documento") or value("tipo_contrato") or value("categoria") or "planilla"
    name = employee_name or value("titulo") or "registro"
    return file_type, name


def standardized_upload_name(file_type, name, original_name):
    extension = os.path.splitext(
        str(original_name).replace("\\", "/").rsplit("/", 1)[-1]
    )[1].lower()
    return "{}_{}_{}_{}{}".format(
        _slug(file_type),
        _slug(name),
        timezone.localdate().isoformat(),
        uuid.uuid4().hex[:8],
        extension,
    )


def private_file_response(upload):
    filename = upload.name.replace("\\", "/").rsplit("/", 1)[-1]
    response = FileResponse(
        upload.open("rb"),
        as_attachment=True,
        filename=filename,
        content_type="application/octet-stream",
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
