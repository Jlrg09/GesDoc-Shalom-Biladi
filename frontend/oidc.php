<?php
declare(strict_types=1);

use Jumbojett\OpenIDConnectClient;

$gesdocConfig = is_file(__DIR__ . '/config.php') ? require __DIR__ . '/config.php' : [];
$gesdocConfig = is_array($gesdocConfig) ? $gesdocConfig : [];
$composerAutoload = __DIR__ . '/vendor/autoload.php';
if (is_file($composerAutoload)) {
    require_once $composerAutoload;
}

function gesdoc_config(string $key, mixed $default = null): mixed
{
    global $gesdocConfig;
    return $gesdocConfig[$key] ?? $default;
}

function gesdoc_start_session(): void
{
    if (session_status() === PHP_SESSION_ACTIVE) {
        return;
    }

    $appUrl = (string) gesdoc_config('app_url', 'https://gestion.shalombiladi.com');
    $secure = parse_url($appUrl, PHP_URL_SCHEME) === 'https';
    session_name((string) gesdoc_config('session_name', 'GESDOCSESSID'));
    session_set_cookie_params([
        'lifetime' => 0,
        'path' => '/',
        'secure' => $secure,
        'httponly' => true,
        'samesite' => 'Lax',
    ]);
    if (!session_start()) {
        throw new RuntimeException('No fue posible iniciar la sesión segura de GesDoc.');
    }
}

function gesdoc_oidc_get_json(string $url): array
{
    $curl = curl_init($url);
    if ($curl === false) {
        throw new RuntimeException('No fue posible consultar la configuración OIDC.');
    }
    curl_setopt_array($curl, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_CONNECTTIMEOUT => 8,
        CURLOPT_TIMEOUT => 12,
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_HTTPHEADER => ['Accept: application/json'],
    ]);
    $body = curl_exec($curl);
    $status = (int) curl_getinfo($curl, CURLINFO_RESPONSE_CODE);
    $error = curl_error($curl);
    unset($curl);

    if (!is_string($body) || $status !== 200) {
        error_log('GesDoc OIDC metadata unavailable: ' . $error . ' (HTTP ' . $status . ')');
        throw new RuntimeException('La metadata OIDC de Auth no responde correctamente.');
    }

    $metadata = json_decode($body, true);
    if (!is_array($metadata)) {
        throw new RuntimeException('Auth devolvió metadata OIDC no válida.');
    }

    return $metadata;
}

function gesdoc_validate_oidc_discovery(): void
{
    $issuer = (string) gesdoc_config('oidc_issuer', 'https://auth.shalombiladi.com');
    if (!function_exists('curl_init')) {
        throw new RuntimeException('PHP cURL no está habilitado en el hosting.');
    }

    if ($issuer !== 'https://auth.shalombiladi.com') {
        throw new RuntimeException('El issuer OIDC de GesDoc no coincide con Auth.');
    }
    $metadata = gesdoc_oidc_get_json($issuer . '/.well-known/openid-configuration');
    if (($metadata['issuer'] ?? null) !== $issuer) {
        throw new RuntimeException('El issuer publicado por Auth no coincide con la URL configurada.');
    }

    $expectedEndpoints = [
        'authorization_endpoint' => $issuer . '/oauth/authorize.php',
        'token_endpoint' => $issuer . '/oauth/token.php',
        'userinfo_endpoint' => $issuer . '/oauth/userinfo.php',
        'jwks_uri' => $issuer . '/oauth/jwks.php',
    ];
    foreach ($expectedEndpoints as $field => $expectedUrl) {
        if (($metadata[$field] ?? null) !== $expectedUrl) {
            throw new RuntimeException('El endpoint OIDC ' . $field . ' no coincide con la configuración esperada.');
        }
    }
    $requiredMetadata = [
        'response_types_supported' => ['code'],
        'grant_types_supported' => ['authorization_code'],
        'code_challenge_methods_supported' => ['S256'],
        'token_endpoint_auth_methods_supported' => ['client_secret_basic'],
        'id_token_signing_alg_values_supported' => ['RS256'],
    ];
    if (($metadata['authorization_response_iss_parameter_supported'] ?? null) !== true) {
        throw new RuntimeException('Auth no anuncia issuer identification en la respuesta de autorización.');
    }
    foreach ($requiredMetadata as $field => $expectedValues) {
        if (($metadata[$field] ?? null) !== $expectedValues) {
            throw new RuntimeException('Auth no publica las capacidades OIDC requeridas en ' . $field . '.');
        }
    }
    foreach (['openid', 'profile', 'email'] as $scope) {
        if (!in_array($scope, $metadata['scopes_supported'] ?? [], true)) {
            throw new RuntimeException('Auth no anuncia el scope OIDC requerido: ' . $scope . '.');
        }
    }

    $jwks = gesdoc_oidc_get_json($metadata['jwks_uri']);
    $keys = $jwks['keys'] ?? null;
    if (!is_array($keys) || $keys === []) {
        throw new RuntimeException('Auth no publica claves OIDC en su JWKS.');
    }
    $hasRsaSigningKey = false;
    foreach ($keys as $key) {
        if (
            is_array($key)
            && ($key['kty'] ?? null) === 'RSA'
            && ($key['alg'] ?? null) === 'RS256'
            && ($key['use'] ?? null) === 'sig'
            && is_string($key['kid'] ?? null)
            && is_string($key['n'] ?? null)
            && is_string($key['e'] ?? null)
        ) {
            $hasRsaSigningKey = true;
            break;
        }
    }
    if (!$hasRsaSigningKey) {
        throw new RuntimeException('Auth no publica una clave RSA RS256 válida en su JWKS.');
    }
}

function gesdoc_oidc_client(): OpenIDConnectClient
{
    $issuer = (string) gesdoc_config('oidc_issuer', 'https://auth.shalombiladi.com');
    $clientId = (string) gesdoc_config('oidc_client_id', '');
    $clientSecret = (string) gesdoc_config('oidc_client_secret', '');
    $redirectUri = (string) gesdoc_config(
        'oidc_redirect_uri',
        'https://gestion.shalombiladi.com/oidc-callback.php'
    );
    $expectedRedirectUri = 'https://gestion.shalombiladi.com/oidc-callback.php';

    if ($clientId === '' || $clientSecret === '' || $clientId === 'REEMPLAZAR' || $clientSecret === 'REEMPLAZAR') {
        throw new RuntimeException('Configura el client_id y el secreto OIDC en frontend/config.php.');
    }
    if ($redirectUri !== $expectedRedirectUri) {
        throw new RuntimeException('El callback OIDC debe coincidir con la URI exacta registrada para GesDoc.');
    }
    if (!class_exists(OpenIDConnectClient::class)) {
        throw new RuntimeException('Falta instalar Composer en frontend/vendor.');
    }

    gesdoc_validate_oidc_discovery();

    $client = new OpenIDConnectClient($issuer, $clientId, $clientSecret);
    $client->setRedirectURL($redirectUri);
    $client->setCodeChallengeMethod('S256');
    $client->setTokenEndpointAuthMethodsSupported(['client_secret_basic']);
    $client->addScope(['profile', 'email']);
    $client->setIssuerValidator(static fn(string $receivedIssuer): bool =>
        hash_equals($issuer, $receivedIssuer)
    );

    return $client;
}

function gesdoc_safe_next(mixed $value): string
{
    if (
        !is_string($value)
        || !str_starts_with($value, '/')
        || str_starts_with($value, '//')
        || str_contains($value, '\\')
        || str_contains($value, "\r")
        || str_contains($value, "\n")
    ) {
        return '/';
    }
    return $value;
}

function gesdoc_error_page(int $status, string $message): never
{
    http_response_code($status);
    header('Content-Type: text/html; charset=utf-8');
    echo '<!doctype html><html lang="es"><meta charset="utf-8"><title>Acceso GesDoc</title>';
    echo '<main><h1>No se pudo iniciar GesDoc</h1><p>' . htmlspecialchars($message, ENT_QUOTES, 'UTF-8');
    echo '</p><a href="/">Volver a GesDoc</a></main></html>';
    exit;
}
