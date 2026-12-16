<?php
declare(strict_types=1);

require_once __DIR__ . '/oidc.php';

function responder(int $status, string $message): never
{
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(['detail' => $message], JSON_UNESCAPED_UNICODE);
    exit;
}

try {
    gesdoc_start_session();
} catch (Throwable $error) {
    error_log('GesDoc API proxy session error: ' . $error->getMessage());
    responder(500, 'No fue posible iniciar la sesión segura de GesDoc.');
}

$apiOrigin = rtrim((string) (getenv('GESDOC_API_ORIGIN') ?: gesdoc_config('api_origin', '')), '/');
if (!function_exists('curl_init')) {
    responder(500, 'PHP cURL no está habilitado en el hosting.');
}

$originParts = parse_url($apiOrigin);
if (
    !$originParts
    || !isset($originParts['scheme'], $originParts['host'])
    || !in_array($originParts['scheme'], ['http', 'https'], true)
    || isset($originParts['user'])
    || isset($originParts['pass'])
    || isset($originParts['query'])
    || isset($originParts['fragment'])
    || (isset($originParts['path']) && !in_array($originParts['path'], ['', '/'], true))
) {
    responder(503, 'Configura api_origin en frontend/config.php antes de usar la API.');
}

$requestUri = $_SERVER['REQUEST_URI'] ?? '';
$path = parse_url($requestUri, PHP_URL_PATH);
if (!is_string($path) || !preg_match('#^/api(?:/|$)#', $path)) {
    responder(404, 'Ruta API no encontrada.');
}

$targetUrl = $apiOrigin . $path;
if (isset($_SERVER['QUERY_STRING']) && $_SERVER['QUERY_STRING'] !== '') {
    $targetUrl .= '?' . $_SERVER['QUERY_STRING'];
}

$method = strtoupper($_SERVER['REQUEST_METHOD'] ?? 'GET');
$allowedMethods = ['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'];
if (!in_array($method, $allowedMethods, true)) {
    responder(405, 'Método HTTP no permitido.');
}

$isCsrfEndpoint = rtrim($path, '/') === '/api/csrf';
if ($isCsrfEndpoint) {
    header('Cache-Control: no-store, no-cache, must-revalidate, max-age=0');
    header('Pragma: no-cache');
}
$safeMethods = ['GET', 'HEAD', 'OPTIONS'];
$accessToken = $_SESSION['gesdoc_access_token'] ?? null;
if (!$isCsrfEndpoint && (!is_string($accessToken) || $accessToken === '')) {
    responder(401, 'La sesión OIDC de GesDoc no está activa.');
}
if (!$isCsrfEndpoint && (int) ($_SESSION['gesdoc_access_token_expires_at'] ?? 0) <= time()) {
    unset($_SESSION['gesdoc_access_token'], $_SESSION['gesdoc_access_token_expires_at']);
    responder(401, 'La sesión OIDC de GesDoc expiró.');
}

if (!in_array($method, $safeMethods, true)) {
    $appUrl = (string) gesdoc_config('app_url', 'https://gestion.shalombiladi.com');
    $appParts = parse_url($appUrl);
    $expectedOrigin = is_array($appParts) && isset($appParts['scheme'], $appParts['host'])
        ? strtolower($appParts['scheme'] . '://' . $appParts['host']
            . (isset($appParts['port']) ? ':' . $appParts['port'] : ''))
        : '';
    $requestOrigin = strtolower($_SERVER['HTTP_ORIGIN'] ?? '');
    $requestCsrf = $_SERVER['HTTP_X_CSRFTOKEN'] ?? '';
    $sessionCsrf = $_SESSION['gesdoc_csrf_token'] ?? '';
    if (
        $expectedOrigin === ''
        || !hash_equals($expectedOrigin, $requestOrigin)
        || !is_string($sessionCsrf)
        || $sessionCsrf === ''
        || !is_string($requestCsrf)
        || !hash_equals($sessionCsrf, $requestCsrf)
    ) {
        responder(403, 'La solicitud no superó la validación CSRF.');
    }
}

$headers = [
    'Accept: ' . ($_SERVER['HTTP_ACCEPT'] ?? 'application/json'),
    'ngrok-skip-browser-warning: 1',
    'X-Forwarded-Proto: ' . (
        (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http'
    ),
];

if (!$isCsrfEndpoint) {
    $headers[] = 'Authorization: Bearer ' . $accessToken;
}

foreach ([
    'HTTP_X_CSRFTOKEN' => 'X-CSRFToken',
    'HTTP_ORIGIN' => 'Origin',
    'HTTP_REFERER' => 'Referer',
] as $serverHeader => $forwardHeader) {
    if (!empty($_SERVER[$serverHeader])) {
        $headers[] = $forwardHeader . ': ' . $_SERVER[$serverHeader];
    }
}

$contentType = $_SERVER['CONTENT_TYPE'] ?? '';
$isMultipart = str_starts_with(strtolower($contentType), 'multipart/form-data');
if ($contentType !== '' && !$isMultipart) {
    $headers[] = 'Content-Type: ' . $contentType;
}

$curl = curl_init($targetUrl);
if ($curl === false) {
    responder(500, 'No fue posible iniciar la conexión con la API.');
}

$options = [
    CURLOPT_CUSTOMREQUEST => $method,
    CURLOPT_HTTPHEADER => $headers,
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_FOLLOWLOCATION => false,
    CURLOPT_CONNECTTIMEOUT => 10,
    CURLOPT_TIMEOUT => 180,
    CURLOPT_SSL_VERIFYPEER => true,
    CURLOPT_SSL_VERIFYHOST => 2,
    CURLOPT_HEADERFUNCTION => static function ($handle, string $headerLine): int {
        $length = strlen($headerLine);
        $separator = strpos($headerLine, ':');
        if ($separator === false) {
            return $length;
        }

        $name = strtolower(trim(substr($headerLine, 0, $separator)));
        $value = trim(substr($headerLine, $separator + 1));
        $allowed = [
            'content-type', 'content-disposition', 'cache-control',
            'set-cookie', 'x-content-type-options',
        ];
        if (in_array($name, $allowed, true)) {
            header($name . ': ' . $value, $name !== 'set-cookie');
        }
        return $length;
    },
];

if ($method === 'HEAD') {
    $options[CURLOPT_NOBODY] = true;
} elseif (in_array($method, ['POST', 'PUT', 'PATCH', 'DELETE'], true)) {
    if ($isMultipart && $method === 'POST') {
        $formFields = $_POST;
        foreach ($_FILES as $fieldName => $file) {
            if (!is_array($file) || ($file['error'] ?? UPLOAD_ERR_NO_FILE) === UPLOAD_ERR_NO_FILE) {
                continue;
            }
            if (($file['error'] ?? UPLOAD_ERR_OK) !== UPLOAD_ERR_OK || !is_uploaded_file($file['tmp_name'])) {
                responder(400, 'No fue posible recibir uno de los archivos enviados.');
            }
            $formFields[$fieldName] = new CURLFile(
                $file['tmp_name'],
                $file['type'] ?: 'application/octet-stream',
                $file['name']
            );
        }
        $options[CURLOPT_POSTFIELDS] = $formFields;
    } else {
        $body = file_get_contents('php://input');
        if ($body !== false && $body !== '') {
            $options[CURLOPT_POSTFIELDS] = $body;
        }
    }
}

curl_setopt_array($curl, $options);
$responseBody = curl_exec($curl);
$curlError = curl_error($curl);
$status = (int) curl_getinfo($curl, CURLINFO_RESPONSE_CODE);
unset($curl);

if ($responseBody === false || $status === 0) {
    error_log('GesDoc API proxy error: ' . $curlError);
    responder(502, 'No fue posible conectar con la API de GesDoc.');
}

if ($isCsrfEndpoint && $status === 200) {
    $csrfResponse = json_decode($responseBody, true);
    if (is_array($csrfResponse) && is_string($csrfResponse['csrfToken'] ?? null)) {
        $_SESSION['gesdoc_csrf_token'] = $csrfResponse['csrfToken'];
        session_write_close();
    } else {
        responder(502, 'La API de GesDoc devolvió una respuesta CSRF inválida.');
    }
}

http_response_code($status);
echo $responseBody;
