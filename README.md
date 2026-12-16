# GesDoc · Shalom Constructor S.A.S. / Shalom Biladi

Portal de gestión documental y dotación con API Django/DRF, PostgreSQL y frontend PHP 8.2+.

## Estructura

```text
backend/
  config/                 Ajustes, rutas, WSGI y conexión con PostgreSQL/SSO
  auth_usuarios/          Identidad SSO, roles, permisos, CSRF y auditoría
  empresas/               Empresas y obras
  empleados/              Expediente y perfil del empleado
  contratos/               Contratos y vencimientos
  documentos/              Documentos personales y archivo corporativo
  seguridad_social/        Planillas mensuales
  dotacion/                Entregas EPP, tallas y solicitudes
frontend/
  index.php                Shell PHP (no contiene formulario de autenticación)
  assets/css/app.css       Interfaz adaptable, colores de marca
  assets/js/app.js         Enrutamiento por rol, API y vistas
docker-compose.yml         Entorno local con PostgreSQL, Redis, API y PHP
```

## API y restricciones por rol

- `GET /api/me/`: identidad, rol efectivo y ficha vinculada.
- `GET /api/dashboard/`: alertas de contratos, documentos y dotación en 30, 15 y 7 días; búsqueda global disponible para ADMIN/RRHH.
- `/api/notificaciones/`: bandeja privada por usuario, contador de no leídas y acciones para marcar una o todas como leídas.
- Recursos: `/api/usuarios/`, `/api/empresas/`, `/api/empleados/`, `/api/contratos/`, `/api/documentos-empleado/`, `/api/documentos-empresa/`, `/api/planillas/`, `/api/dotacion/entregas/`, `/api/dotacion/solicitudes/`, `/api/actividad/`.
- Integración del sitio Shalom Biladi: `/api/comercial/jobs/`, `/api/comercial/projects/`, `/api/comercial/quotes/`, `/api/comercial/applications/` y `/api/comercial/audit/`. Django llama a `api.php` con Bearer token; el navegador nunca recibe `API_TOKEN` y no hay conexión MySQL directa. Las rutas `/api/comercial/local/jobs/` y `/api/comercial/local/projects/` son el catálogo local heredado de GesDoc.
- Archivos privados: acción `/archivo/` en contratos, documentos personales y corporativos, planillas y CV. En GesDoc, **Ver** abre PDF e imágenes en un visualizador integrado; los formatos no compatibles ofrecen la descarga. El botón **Descargar** se conserva siempre. Los binarios no deben publicarse desde el servidor web/Cloudflare como una ruta estática.
- Los archivos nuevos aceptan PDF, JPG/JPEG, PNG, DOCX y XLSX de hasta 20 MB. Se valida su firma/contenido y ClamAV los escanea antes de guardarlos; si el antivirus no está disponible o no puede completar el análisis, la carga se rechaza. Los nombres se guardan como `tipo_nombre_fecha_id.ext`; los archivos existentes no se renombran.
- Los endpoints de archivo requieren sesión y permisos del recurso, descargan como adjunto y envían `Cache-Control: private, no-store` y `X-Content-Type-Options: nosniff`. ClamAV solo está expuesto dentro de la red privada de Docker.
- ADMIN y RRHH pueden operar datos de equipo; el colaborador queda filtrado por `user.empleado_id`, puede consultar solo su expediente y crear solicitudes de dotación. La API vuelve a validar los permisos aunque se invoquen rutas manualmente.
- **Personas y dotación** muestra empleados en tarjetas o lista, con filtros y agrupación por obra/empresa, cargo y rol GesDoc. Cada persona abre un expediente con navegación para su ficha, documentos personales, contratos, seguridad social/afiliaciones y dotación. Las tallas se guardan en la ficha del empleado y se usan como referencia para la próxima entrega.
- El botón de campana muestra notificaciones privadas para todos los roles. ADMIN/RRHH reciben los vencimientos del equipo; COLABORADOR solo los de sus propios documentos, contrato y dotación. Las solicitudes nuevas avisan a ADMIN/RRHH y su aprobación o rechazo al colaborador.
- Los avisos de vencimiento se generan a 30, 15 y 7 días y el día del vencimiento, sin duplicar cada umbral. Incluyen contratos, documentos personales (también soportes de seguridad social/ARL), documentos corporativos y dotaciones activas. La vigencia inicial de una entrega de dotación es 120 días, editable al registrar cada artículo; es una sugerencia operativa, no una vida útil normativa del EPP.
- El correo usa SMTP, configurado solo en `backend/.env` con `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` o `EMAIL_USE_SSL`, `DEFAULT_FROM_EMAIL` y `NOTIFICATION_APP_URL`. No guardes credenciales SMTP en el frontend ni las compartas en el chat. Las notificaciones de GesDoc siguen visibles en la campana si falta la configuración SMTP; los correos pendientes se intentan nuevamente al configurar el servicio. Celery Beat activa el envío cada cinco minutos solo cuando existe `EMAIL_HOST` y `DEFAULT_FROM_EMAIL`.
- La opción **Cuentas / correos** y el CRUD `/api/usuarios/` están reservados a ADMIN. Las cuentas GesDoc se vinculan al `sub` estable de OIDC; el correo no sustituye al identificador SSO. El alta crea cuentas sin contraseña local, permite asignar rol/empleado, activar o desactivar el acceso y eliminar cuentas. La API impide que un administrador se elimine o desactive a sí mismo o deje el sistema sin un administrador activo.
- Para crear/editar recursos de forma manual, usar la API REST con credenciales SSO; el frontend incluye formularios para altas de empleados, empresas, documentos, planillas, contratos y entregas de dotación.

Las rutas comerciales requieren un usuario GesDoc ADMIN o RRHH. Configura en `backend/.env`:

```dotenv
API_BASE_URL=https://tu-dominio-real.com/api.php
API_TOKEN=token-privado-del-servidor
```

La plantilla `backend/.env.example` contiene valores de referencia; reemplaza el host por el dominio real antes de usar la integración. `SHALOM_BILADI_API_BASE_URL` y `SHALOM_BILADI_API_TOKEN` siguen aceptándose como nombres alternativos para instalaciones existentes. No pongas el token en el frontend ni lo registres en logs. Los listados usan `limit`, `offset` y `total`; las pantallas permiten filtrar vacantes por área, proyectos por categoría/estado y auditoría por entidad. En los formularios se ingresa el texto en español y Django completa inglés, portugués y francés (`en`, `pt`, `fr`) mediante el traductor local configurado; si no está disponible, la operación devuelve un error y no publica contenido incompleto. El tipo de contrato se elige de una lista traducida. Cerrar vacantes y archivar proyectos conserva los registros en Shalom Biladi. Los CV se obtienen mediante `/api/comercial/applications/{id}/cv/` y se envían como PDF privado, sin almacenarlos en GesDoc.

### Integración OIDC

GesDoc usa **OpenID Connect Authorization Code + PKCE S256** mediante `jumbojett/openid-connect-php`. No hay formulario de login local: `/login.php` solo redirige al portal `auth.shalombiladi.com`; `/oidc-callback.php` valida `state`, `iss`, firma RS256, `aud`, `exp`, `iat`, `nonce` y que `sub` coincida con UserInfo.

El discovery esperado es `https://auth.shalombiladi.com/.well-known/openid-configuration`; debe anunciar los endpoints indicados por Auth y `code_challenge_methods_supported` con `S256`. Para un cliente confidencial, el intercambio usa `client_secret_basic`. El `client_secret` vive únicamente en `frontend/config.php` en Hostinger, nunca en JavaScript, Git ni este backend Django.

**Verificación de Auth (30 de noviembre de 2026):** el discovery estándar responde HTTP 200 y anuncia el issuer, endpoints, Authorization Code, `client_secret_basic`, PKCE `S256` y firma `RS256` esperados. JWKS responde HTTP 503; por ello aún no se puede validar la clave ni completar de forma segura un login real. No cambies la URL estándar ni desactives validaciones. El administrador de Auth debe configurar `OIDC_PRIVATE_KEY_PATH` y `OIDC_KEY_ID` en el entorno del servidor, asegurarse de que la clave RSA privada exista fuera del directorio público y sea legible por PHP, y volver a probar `/oauth/jwks.php` hasta obtener HTTP 200 con una clave pública RSA de firma.

Después del login, PHP mantiene el access token opaco en una sesión local `HttpOnly`, `Secure` y `SameSite=Lax`. El proxy PHP envía ese token como Bearer a Django; Django verifica el token llamando `OIDC_USERINFO_URL` y mapea el `sub` al usuario GesDoc aprovisionado. El token dura 10 minutos; no hay refresh token y un `401` inicia otra vez el flujo OIDC. El cierre de sesión de GesDoc elimina la sesión local; Auth no ofrece cierre RP-initiated/back-channel.

El proxy `/api/...` mantiene las peticiones del navegador en el mismo origen `gestion.shalombiladi.com`, reenvía solo el access token de la sesión PHP y valida `Origin` más un token CSRF vinculado a esa sesión para mutaciones. El navegador no envía credenciales a ngrok.

## Prueba desde Hostinger con el backend de este PC

### 1. Levantar la API en este PC

Docker Desktop está instalado. Desde la raíz del workspace, crea el `.env` local con secreto aleatorio y desactiva el modo debug antes de abrir el túnel:

```powershell
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
$secret = python -c "import secrets; print(secrets.token_urlsafe(48))"
$envLines = Get-Content backend\.env
$envLines = $envLines -replace '^DJANGO_SECRET_KEY=.*$', "DJANGO_SECRET_KEY=$secret"
$envLines = $envLines -replace '^DJANGO_DEBUG=.*$', 'DJANGO_DEBUG=false'
[System.IO.File]::WriteAllLines((Resolve-Path backend\.env), $envLines, (New-Object System.Text.UTF8Encoding($false)))
Remove-Variable secret
docker compose up --build -d
docker compose ps
```

La API solo se publica en `127.0.0.1:8000`; PostgreSQL y Redis permanecen dentro de Docker. Compose admite los dominios de túnel gratuitos `.ngrok-free.app` y `.ngrok-free.dev` en `DJANGO_ALLOWED_HOSTS`. Comprueba:

```powershell
Invoke-WebRequest http://localhost:8000/api/csrf/ -UseBasicParsing
Invoke-WebRequest http://localhost:8081/ -UseBasicParsing
```

### 2. Crear el cliente OIDC en Auth

Registra GesDoc como cliente confidencial con:

- Origen permitido: `https://gestion.shalombiladi.com`
- Callback exacto: `https://gestion.shalombiladi.com/oidc-callback.php`
- Flujo Authorization Code, `client_secret_basic` y PKCE `S256`
- Scopes: `openid profile email`

Guarda localmente el `client_id` y `client_secret` emitidos. No los compartas en el chat.

El cliente aún requiere registro en la base de Auth. La base local de Auth no está configurada en este entorno y no se dispone de conexión administrativa al servidor, así que todavía no se han generado ni guardado credenciales de GesDoc. No copies valores ficticios al `config.php`.

### 3. Abrir el túnel ngrok

ngrok está instalado en este PC. Guarda el authtoken de la cuenta en el perfil local de ngrok (no en el repositorio ni en Hostinger):

```powershell
ngrok config add-authtoken TU_TOKEN_DE_NGROK
ngrok http 8000
```

Copia la URL HTTPS de ngrok, por ejemplo `https://ejemplo.ngrok-free.app`. El hostname puede cambiar al reiniciar el túnel; si cambia, actualiza `api_origin` en `config.php` en Hostinger. Ngrok requiere que el proceso siga activo en este PC.

### 4. Subir el frontend a Hostinger

Sube el contenido de `frontend/` al document root de `gestion.shalombiladi.com` (normalmente `public_html/`), incluidos `.htaccess`, `api-proxy.php`, `oidc.php`, los endpoints PHP, `assets/` y `vendor/`. No subas `config.example.php` como configuración final ni ningún `.env`. Si no subes `vendor/`, ejecuta `composer install --no-dev --no-interaction --prefer-dist --optimize-autoloader` en el directorio del sitio por SSH/Terminal de Hostinger.

Copia `config.example.php` como `config.php` en Hostinger y configura allí el secreto privado:

```php
return [
    'api_base' => '/api',
    'api_origin' => 'https://ejemplo.ngrok-free.app',
    'auth_url' => 'https://auth.shalombiladi.com',
    'app_url' => 'https://gestion.shalombiladi.com',
    'session_name' => 'GESDOCSESSID',
    'oidc_issuer' => 'https://auth.shalombiladi.com',
    'oidc_client_id' => 'EL_CLIENT_ID_REGISTRADO',
    'oidc_client_secret' => 'EL_SECRETO_PRIVADO',
    'oidc_redirect_uri' => 'https://gestion.shalombiladi.com/oidc-callback.php',
];
```

El archivo `config.php` está ignorado por Git y bloqueado para descargas directas. Hostinger debe tener PHP 8.2+, cURL y `mod_rewrite`. Verifica primero `https://gestion.shalombiladi.com/api/csrf/` (JSON/HTTP 200); sin login, `/api/me/` devuelve `401` y GesDoc inicia OIDC.

Al actualizar el frontend, sube también `index.php` y los archivos `assets/js/app.js` y `assets/css/app.css`. `index.php` añade la fecha de modificación a las URLs de los assets y evita cachear el shell; si Cloudflare o el hosting conserva el HTML anterior, purga la caché de `gestion.shalombiladi.com` y recarga el sitio con Ctrl+F5. Comprueba en el HTML que `app.js` tenga `?v=` antes de verificar cambios del menú.

Después de completar un login OIDC, `https://gestion.shalombiladi.com/oidc-identity.php` devuelve solo el `sub` de la sesión GesDoc activa (sin access token) y usa `Cache-Control: no-store`. Ese es el valor estable que debe pasarse como `--external-id` al aprovisionar la cuenta; no uses el correo como identificador. El callback también guarda el `sub` únicamente en la sesión PHP del usuario.

En el PC, aprovisiona el mismo `sub` devuelto por UserInfo y el rol:

```powershell
docker compose exec backend python manage.py provision_sso_user --username ana --external-id SUB_DE_USERINFO --rol COLABORADOR --empleado-id 1 --email ana@ejemplo.com
docker compose logs -f backend
```

Para detener el entorno local: `docker compose down`. PostgreSQL persiste en `gesdoc-postgres`. El worker y Celery Beat se inician con Compose: Beat crea las alertas diariamente a las 7:00 a. m. y procesa correos pendientes cada cinco minutos. Configura SMTP antes de esperar entregas por correo. El túnel con Django `runserver` es solo para pruebas temporales, no para producción.

### Desarrollo sin Docker

1. Crea PostgreSQL y una base/usuario GesDoc, copia `backend\.env.example` a `backend\.env` y ajusta `DATABASE_URL`.
2. Desde `backend`:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py manage.py makemigrations
py manage.py migrate
py manage.py runserver
```

3. En otra terminal, sirve PHP y el proxy local:

```powershell
$env:GESDOC_API_ORIGIN = 'http://localhost:8000'
php -S localhost:8081 -t frontend frontend/router.php
```

Las cargas locales requieren un daemon ClamAV en `127.0.0.1:3310`; configura `CLAMAV_HOST`, `CLAMAV_PORT` y `CLAMAV_TIMEOUT_SECONDS` en `backend/.env`. Con Docker Compose, el servicio ClamAV se inicia junto con la API. Reserva aproximadamente 4 GB de RAM para Docker Desktop, según la recomendación de ClamAV. El límite de 20 MB también requiere `upload_max_filesize` de al menos 21 MB y `post_max_size` de al menos 24 MB en PHP; esos valores están configurados para el contenedor frontend y deben ajustarse en el panel PHP de Hostinger si sus límites actuales son menores.

Para una prueba de login OIDC, usa el callback HTTPS registrado; el servidor PHP integrado de localhost no puede completar ese callback si la URI de retorno registrada es Hostinger.

## Comprobación por rol

Con Auth y `OIDC_USERINFO_URL` activos y un usuario aprovisionado para el `sub` de UserInfo:

```powershell
curl.exe -i http://localhost:8000/api/me/ -H "Authorization: Bearer ACCESS_TOKEN_DE_PRUEBA"
curl.exe -i http://localhost:8000/api/empleados/ -H "Authorization: Bearer ACCESS_TOKEN_DE_PRUEBA"
curl.exe -i http://localhost:8000/api/documentos-empresa/ -H "Authorization: Bearer ACCESS_TOKEN_DE_PRUEBA"
```

Sin Bearer token se espera `401`. Un colaborador debe recibir su propio perfil/listados, `403` al intentar crear/editar recursos administrativos y `404` al solicitar por ID el recurso de otro empleado. `/api/empresas/`, `/api/documentos-empresa/`, `/api/dashboard/` y `/api/actividad/` están reservados a ADMIN/RRHH o ADMIN según el recurso. Para mutaciones desde el portal, PHP verifica `Origin` y el token CSRF de su sesión.
#   G e s D o c - S h a l o m - B i l a d i  
 