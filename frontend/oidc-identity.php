<?php
declare(strict_types=1);

require __DIR__ . '/oidc.php';

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, private');
header('X-Content-Type-Options: nosniff');

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'GET') {
    header('Allow: GET');
    http_response_code(405);
    echo json_encode(['error' => 'Método no permitido.']);
    exit;
}

try {
    gesdoc_start_session();
    $subject = $_SESSION['gesdoc_sub'] ?? null;
    $accessToken = $_SESSION['gesdoc_access_token'] ?? null;
    $expiresAt = (int) ($_SESSION['gesdoc_access_token_expires_at'] ?? 0);
    if (
        !is_string($subject)
        || $subject === ''
        || !is_string($accessToken)
        || $accessToken === ''
        || $expiresAt <= time()
    ) {
        http_response_code(401);
        echo json_encode(['error' => 'No hay una sesión OIDC activa.']);
        exit;
    }

    echo json_encode(['sub' => $subject], JSON_UNESCAPED_SLASHES);
} catch (Throwable $error) {
    error_log('GesDoc OIDC identity lookup failed: ' . $error->getMessage());
    http_response_code(503);
    echo json_encode(['error' => 'No fue posible consultar la identidad OIDC.']);
}
