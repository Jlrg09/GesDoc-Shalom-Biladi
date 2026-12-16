# GesDoc · Shalom Biladi

**GesDoc** es la plataforma interna de **Shalom Constructor S.A.S.** para centralizar la gestión documental, contractual y humana de colaboradores, empresas y obras.

Incluye un backend REST desarrollado con Django REST Framework, un portal responsive construido con PHP y JavaScript, autenticación mediante OpenID Connect, almacenamiento protegido de archivos y automatizaciones ejecutadas con Celery.

## Vista general

GesDoc permite administrar el ciclo operativo de las personas vinculadas a la organización desde una interfaz unificada:

- Expedientes completos de empleados y sus datos de contacto.
- Empresas, obras y asignaciones laborales.
- Contratos, vencimientos y seguimiento documental.
- Documentos personales y documentos corporativos.
- Planillas y afiliaciones de seguridad social.
- Entregas de dotación, tallas y solicitudes de colaboradores.
- Alertas privadas por usuario y notificaciones por correo electrónico.
- Administración de cuentas vinculadas a identidad SSO.
- Auditoría de operaciones sensibles.
- Integración con el catálogo comercial de Shalom Biladi.

## Arquitectura

```text
                         ┌──────────────────────────────┐
                         │  Auth Shalom Biladi (OIDC)   │
                         │  Authorization Code + PKCE   │
                         └──────────────┬───────────────┘
                                        │
┌──────────────┐    HTTPS/Session    ┌───▼──────────────────┐
│ Navegador    │ ◄─────────────────► │ PHP 8.2 + Apache     │
│ GesDoc UI    │                     │ Proxy/API + sesión   │
└──────────────┘                     └──────────┬───────────┘
                                                │ Bearer token
                                        ┌───────▼──────────────┐
                                        │ Django REST API      │
                                        │ PostgreSQL / Redis   │
                                        │ Celery Worker/Beat   │
                                        │ ClamAV               │
                                        └──────────────────────┘
```

| Capa | Tecnología |
| --- | --- |
| Frontend | PHP 8.2, JavaScript, CSS, Apache, OpenID Connect PHP |
| API | Python 3.12, Django 5, Django REST Framework |
| Datos | PostgreSQL 16 |
| Caché y tareas | Redis 7, Celery, Celery Beat |
| Seguridad de archivos | ClamAV |
| Contenedores | Docker Compose |

## Funcionalidades principales

### Administración de personas

- Gestión de empleados con empresa asignada, cargo, estado y datos de contacto.
- Registro de tallas de camisa y pantalón.
- Expediente central con navegación por ficha, documentos, contratos, seguridad social y dotación.
- Agrupación y filtros por empresa, obra, cargo y estado.

### Contratos y documentos

- Registro de contratos y fechas de vencimiento.
- Gestión de documentos personales y corporativos.
- Alertas preventivas configuradas a 30, 15, 7 y 0 días.
- Visualización integrada de PDF e imágenes.
- Descarga controlada de archivos privados.
- Validación de firmas y extensiones; máximo de 20 MB por archivo.
- Análisis antivirus obligatorio antes de almacenar un archivo.

### Dotación y seguridad laboral

- Entrega de elementos de protección personal.
- Vigencia configurable por artículo.
- Solicitudes creadas por colaboradores y aprobadas o rechazadas por administración.
- Tallas visibles en el expediente del empleado como referencia para nuevas entregas.
- Indicadores de vencimientos y entregas vigentes.

### Roles y permisos

| Rol | Alcance |
| --- | --- |
| `ADMIN` | Administración completa, usuarios, roles, empresas, empleados, expedientes y recursos corporativos |
| `RRHH` | Operación del equipo y recursos asignados; consulta y administración según cada módulo |
| `COLABORADOR` | Acceso a su expediente, documentos propios, contratos propios y solicitudes de dotación |

Las autorizaciones se aplican tanto en el frontend como en la API. Django valida nuevamente los permisos en cada operación y restringe los recursos de cada colaborador mediante su empleado vinculado.

### Notificaciones y comunicaciones

- Campana privada con contador de mensajes no leídos.
- Alertas de contratos, documentos personales, documentos corporativos, afiliaciones y dotación.
- Avisos separados por rol y usuario.
- Cola de correos para SMTP con reintentos desde Celery Beat.
- Registro de actividad para creación, actualización y eliminación de recursos.

## Integraciones

### OpenID Connect

GesDoc utiliza **Authorization Code + PKCE S256** contra el proveedor OIDC de Shalom Biladi.

La capa PHP conserva una sesión local protegida y entrega el access token al API proxy como Bearer. Django verifica el token con el endpoint `OIDC_USERINFO_URL` y vincula la cuenta mediante el identificador estable `sub`, no por correo electrónico.

La configuración del proveedor debe anunciar:

- Issuer y endpoints OIDC válidos.
- Authorization Code.
- `client_secret_basic`.
- PKCE `S256`.
- Firma de ID Token con `RS256`.
- JWKS accesible con claves RSA de firma.

El callback registrado en el proveedor debe coincidir exactamente con:

```text
https://gestion.shalombiladi.com/oidc-callback.php
```

No se utiliza el formulario de login local.

### Shalom Biladi comercial

La plataforma puede consultar y gestionar recursos comerciales a través de la API de Shalom Biladi:

- Vacantes y procesos de selección.
- Proyectos.
- Cotizaciones.
- Postulaciones y currículums.
- Auditoría comercial.

Las rutas comerciales están protegidas y requieren usuario GesDoc `ADMIN` o `RRHH`. Las credenciales privadas se conservan únicamente en `backend/.env`; el navegador no recibe el token de integración.

### Inteligencia de traducción

Los formularios comerciales aceptan texto principal en español y pueden generar equivalentes en inglés, portugués y francés mediante un proveedor local compatible con Ollama.

Una operación no publica contenido incompleto si el servicio de traducción no está disponible.

## Estructura del repositorio

```text
.
├── backend/
│   ├── config/                    Django settings, routing y Celery
│   ├── auth_usuarios/             OIDC, roles, permisos, alertas y auditoría
│   ├── empresas/                  Empresas y obras
│   ├── empleados/                Fichas y datos laborales
│   ├── contratos/                Contratos y vencimientos
│   ├── documentos/               Documentos personales y corporativos
│   ├── seguridad_social/         Planillas y afiliaciones
│   ├── dotacion/                 Entregas y solicitudes
│   ├── integraciones_comerciales/ API comercial y traducción
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── assets/css/
│   ├── assets/js/
│   ├── index.php
│   ├── login.php
│   ├── oidc-callback.php
│   ├── api-proxy.php
│   └── vendor/
├── clamav/
├── infra/
│   ├── postgres/
│   └── redis/
└── docker-compose.yml
```

## Requisitos

### Desarrollo local

- Docker Desktop
- 4 GB de memoria recomendados para Docker
- PHP 8.2 o superior
- Composer
- Python 3.12, si se ejecuta sin contenedores
- PostgreSQL, si se ejecuta sin Docker

### Producción

- PHP 8.2+, cURL y `mod_rewrite`
- HTTPS en el frontend
- PostgreSQL
- Redis
- ClamAV
- Proveedor OIDC configurado
- Certificado TLS válido

## Ejecución con Docker

1. Crear el archivo de entorno local:

```powershell
Copy-Item backend\.env.example backend\.env
```

2. Generar una clave Django y reemplazar `DJANGO_SECRET_KEY` en `backend/.env`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

3. Configurar `.env` para el entorno local:

```dotenv
DJANGO_DEBUG=false
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,backend
FRONTEND_ORIGINS=http://localhost:8081
CSRF_TRUSTED_ORIGINS=http://localhost:8081
OIDC_USERINFO_URL=https://auth.shalombiladi.com/oauth/userinfo.php
```

4. Construir e iniciar los servicios:

```powershell
docker compose up --build -d
docker compose ps
```

Servicios disponibles:

| Servicio | Dirección |
| --- | --- |
| Portal PHP | `http://localhost:8081` |
| API Django | `http://127.0.0.1:8000` |
| PostgreSQL | Red interna de Docker |
| Redis | Red interna de Docker |
| ClamAV | Red interna de Docker |

Comprobar la API:

```powershell
Invoke-WebRequest http://127.0.0.1:8000/api/csrf/ -UseBasicParsing
Invoke-WebRequest http://localhost:8081/ -UseBasicParsing
```

Detener el entorno:

```powershell
docker compose down
```

El volumen `gesdoc-postgres` conserva la base de datos al detener los contenedores.

## Ejecución sin Docker

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

En otra terminal, instalar dependencias PHP y servir el portal:

```powershell
cd frontend
composer install --no-dev --prefer-dist --optimize-autoloader
$env:GESDOC_API_ORIGIN = 'http://127.0.0.1:8000'
php -S localhost:8081 -t . router.php
```

Para las cargas de archivos sin Docker debe existir un daemon ClamAV disponible en `CLAMAV_HOST` y `CLAMAV_PORT`.

## Variables de entorno

### Backend

| Variable | Descripción |
| --- | --- |
| `DJANGO_SECRET_KEY` | Clave criptográfica privada de Django |
| `DJANGO_DEBUG` | Habilita el modo debug; debe ser `false` en producción |
| `DJANGO_ALLOWED_HOSTS` | Hosts o dominios autorizados |
| `DATABASE_URL` | Conexión PostgreSQL o SQLite |
| `OIDC_USERINFO_URL` | Endpoint usado por Django para validar el access token |
| `FRONTEND_ORIGINS` | Orígenes CORS autorizados |
| `CSRF_TRUSTED_ORIGINS` | Orígenes confiables para CSRF |
| `TRUST_PROXY_SSL_HEADER` | Confía en `X-Forwarded-Proto` cuando existe un proxy TLS |
| `REDIS_URL` | Conexión Redis usada por Celery |
| `CACHE_URL` | Conexión Redis usada por caché |
| `EMAIL_HOST` | Servidor SMTP |
| `EMAIL_PORT` | Puerto SMTP |
| `EMAIL_HOST_USER` | Usuario SMTP |
| `EMAIL_HOST_PASSWORD` | Contraseña SMTP |
| `EMAIL_USE_TLS` | Activa STARTTLS |
| `EMAIL_USE_SSL` | Activa conexión SSL/TLS directa |
| `DEFAULT_FROM_EMAIL` | Remitente predeterminado |
| `NOTIFICATION_APP_URL` | URL pública usada en notificaciones |
| `API_BASE_URL` | Endpoint externo comercial |
| `API_TOKEN` | Token privado de la API comercial |
| `TRANSLATION_PROVIDER_URL` | Endpoint del proveedor de traducción |
| `TRANSLATION_MODEL` | Modelo utilizado para traducción |
| `CLAMAV_HOST` | Host del servicio ClamAV |
| `CLAMAV_PORT` | Puerto de ClamAV |
| `CLAMAV_TIMEOUT_SECONDS` | Tiempo máximo de análisis |
| `MAX_FILE_UPLOAD_SIZE_MB` | Tamaño máximo permitido por archivo |

`SHALOM_BILADI_API_BASE_URL` y `SHALOM_BILADI_API_TOKEN` también son aceptadas por compatibilidad.

### Frontend

Crear `frontend/config.php` fuera de control de versiones, con valores similares a:

```php
<?php

return [
    'api_base' => '/api',
    'api_origin' => 'https://api.gestion.shalombiladi.com',
    'auth_url' => 'https://auth.shalombiladi.com',
    'app_url' => 'https://gestion.shalombiladi.com',
    'session_name' => 'GESDOCSESSID',
    'oidc_issuer' => 'https://auth.shalombiladi.com',
    'oidc_client_id' => 'CLIENT_ID_REGISTRADO',
    'oidc_client_secret' => 'SECRETO_PRIVADO',
    'oidc_redirect_uri' => 'https://gestion.shalombiladi.com/oidc-callback.php',
];
```

`frontend/config.php` está excluido por `.gitignore`. Nunca debe incluirse en el repositorio ni exponerse por JavaScript.

## API REST

Todos los endpoints usan autenticación OIDC y JSON como representación principal.

| Recurso | Ruta base |
| --- | --- |
| Identidad | `/api/me/` |
| Dashboard | `/api/dashboard/` |
| CSRF | `/api/csrf/` |
| Empresas | `/api/empresas/` |
| Empleados | `/api/empleados/` |
| Contratos | `/api/contratos/` |
| Documentos de empleado | `/api/documentos-empleado/` |
| Documentos corporativos | `/api/documentos-empresa/` |
| Planillas | `/api/planillas/` |
| Entregas de dotación | `/api/dotacion/entregas/` |
| Solicitudes de dotación | `/api/dotacion/solicitudes/` |
| Notificaciones | `/api/notificaciones/` |
| Usuarios GesDoc | `/api/usuarios/` |
| Auditoría | `/api/actividad/` |
| Vacantes comerciales | `/api/comercial/jobs/` |
| Proyectos comerciales | `/api/comercial/projects/` |
| Cotizaciones | `/api/comercial/quotes/` |
| Postulaciones | `/api/comercial/applications/` |
| Auditoría comercial | `/api/comercial/audit/` |

Ejemplo de consulta autenticada:

```powershell
curl.exe -i http://127.0.0.1:8000/api/me/ `
  -H "Authorization: Bearer ACCESS_TOKEN"
```

Sin token válido, la API responde `401`. Las operaciones no autorizadas responden `403` y los recursos ajenos al colaborador pueden responder `404`.

## Aprovisionamiento de usuarios

Las cuentas GesDoc se vinculan al identificador estable `sub` entregado por el proveedor OIDC. El correo electrónico no reemplaza este identificador.

Ejemplo:

```powershell
docker compose exec backend python manage.py provision_sso_user `
  --username ana `
  --external-id SUB_DE_USERINFO `
  --rol COLABORADOR `
  --empleado-id 1 `
  --email ana@ejemplo.com
```

Roles admitidos:

- `ADMIN`
- `RRHH`
- `COLABORADOR`

## Seguridad

- Sin login local con contraseña: la autenticación depende de OIDC.
- Validación de `state`, issuer, audiencia, expiración, nonce y firma.
- PKCE con método `S256`.
- Sesiones PHP `HttpOnly`, seguras en HTTPS y `SameSite=Lax`.
- Token OIDC nunca expuesto al JavaScript.
- Protección CORS y CSRF en mutaciones.
- Acceso privado a archivos mediante endpoints autorizados.
- Cabeceras `X-Content-Type-Options: nosniff` y `Cache-Control: private, no-store`.
- Validación de extensión y firma de contenido.
- Escaneo antivirus antes de conservar archivos.
- ClamAV aislado dentro de la red Docker.
- Credenciales SMTP, SSO y APIs externas fuera del frontend y de Git.

## Pruebas

Ejecutar las pruebas del backend dentro de Docker:

```powershell
docker compose exec backend python manage.py test
```

O desde el entorno virtual local:

```powershell
cd backend
python manage.py test
```

Las comprobaciones incluyen autenticación, permisos, notificaciones, seguridad de archivos y integraciones comerciales.

## Despliegue

### Frontend

1. Crear `frontend/config.php` en el hosting con las credenciales privadas del cliente OIDC.
2. Subir el contenido de `frontend/`, excepto archivos locales y `vendor/` si Composer se ejecuta en el servidor.
3. Ejecutar Composer con optimización de autoload.
4. Confirmar PHP 8.2+, cURL y `mod_rewrite`.
5. Configurar HTTPS y registrar el callback OIDC exacto.
6. Configurar `upload_max_filesize` y `post_max_size` para aceptar el límite de GesDoc.

### Backend

1. Configurar PostgreSQL y Redis persistentes.
2. Definir `DJANGO_SECRET_KEY` mediante una cadena aleatoria.
3. Configurar `DJANGO_DEBUG=false`.
4. Definir hosts, orígenes CORS y orígenes CSRF.
5. Ejecutar migraciones.
6. Iniciar Django detrás de HTTPS.
7. Iniciar el worker y Beat de Celery.
8. Habilitar ClamAV y configurar su red privada.
9. Configurar SMTP si se requieren correos.

Ejemplo de migraciones:

```powershell
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py collectstatic --noinput
```

No publiques el backend directamente desde el directorio de archivos ni sirvas `MEDIA_ROOT` como contenido público. Los archivos deben descargarse mediante rutas autorizadas.

## Mantenimiento

### Celery Beat

- Genera alertas de vencimiento todos los días a las 7:00 a. m., hora de Bogotá.
- Revisa correos pendientes cada cinco minutos cuando SMTP está configurado.
- Evita duplicar alertas mediante claves de evento únicas.

### Archivos

El nombre generado usa el tipo de archivo, nombre o identificación, fecha e identificador interno. Los archivos existentes no se renombran automáticamente.

Formatos admitidos:

- PDF
- JPG/JPEG
- PNG
- DOCX
- XLSX

### Solución de problemas

| Síntoma | Comprobación |
| --- | --- |
| `401` sin iniciar sesión | Validar el callback, el token y `OIDC_USERINFO_URL` |
| `403` en una mutación | Revisar `Origin`, CSRF y permisos del usuario |
| Archivos rechazados | Revisar tamaño, formato, ClamAV y variables de entorno |
| API no accesible | Revisar el contenedor, el puerto 8000 y `DJANGO_ALLOWED_HOSTS` |
| Portal no carga cambios | Confirmar la versión `?v=` de los assets y limpiar caché |
| Correos no enviados | Revisar SMTP, remitente y los logs de Celery |
| Traducciones no disponibles | Revisar Ollama, el modelo y `TRANSLATION_PROVIDER_URL` |

Consultar logs:

```powershell
docker compose logs -f backend
docker compose logs -f worker
docker compose logs -f beat
docker compose logs -f clamav
```
