from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from empleados.models import Empleado
from auth_usuarios.models import UsuarioGesDoc


class Command(BaseCommand):
    help = "Crea o actualiza el vínculo local de una identidad administrada por el SSO."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--external-id", required=True, help="Claim sub estable devuelto por OIDC UserInfo.")
        parser.add_argument("--rol", required=True)
        parser.add_argument("--empleado-id", type=int)
        parser.add_argument("--email", default="")
        parser.add_argument("--first-name", default="")
        parser.add_argument("--last-name", default="")

    @transaction.atomic
    def handle(self, *args, **options):
        aliases = {
            "ADMINISTRADOR": "ADMIN",
            "ADMINISTRATOR": "ADMIN",
            "HEADHUNTER": "RRHH",
            "HEAD_HUNTER": "RRHH",
            "RECURSOS": "RRHH",
            "RECURSOS_HUMANOS": "RRHH",
            "GERENTE": "RRHH",
            "MANAGER": "RRHH",
            "EMPLOYEE": "COLABORADOR",
        }
        role = aliases.get(options["rol"].strip().upper(), options["rol"].strip().upper())
        if role not in UsuarioGesDoc.Rol.values:
            raise CommandError("--rol debe ser ADMIN, RRHH o COLABORADOR (se aceptan alias de RRHH).")

        employee = None
        if options["empleado_id"]:
            try:
                employee = Empleado.objects.get(pk=options["empleado_id"])
            except Empleado.DoesNotExist as error:
                raise CommandError("No existe el empleado indicado.") from error
        if role == UsuarioGesDoc.Rol.COLABORADOR and employee is None:
            raise CommandError("COLABORADOR requiere --empleado-id.")

        user, created = UsuarioGesDoc.objects.get_or_create(
            external_id=options["external_id"],
            defaults={"username": options["username"]},
        )
        user.username = options["username"]
        user.email = options["email"]
        user.first_name = options["first_name"]
        user.last_name = options["last_name"]
        user.rol = role
        user.empleado = employee
        user.is_active = True
        user.set_unusable_password()
        user.save()
        self.stdout.write(self.style.SUCCESS(
            f"Identidad SSO {'creada' if created else 'actualizada'} para {user.username} ({role})."
        ))
