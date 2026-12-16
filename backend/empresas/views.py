from auth_usuarios.audit import AuditedModelViewSet
from auth_usuarios.permissions import EsAdminORRHH
from .models import Empresa
from .serializers import EmpresaSerializer


class EmpresaViewSet(AuditedModelViewSet):
    queryset = Empresa.objects.all()
    serializer_class = EmpresaSerializer
    permission_classes = [EsAdminORRHH]
