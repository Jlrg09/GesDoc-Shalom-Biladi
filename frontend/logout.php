<?php
declare(strict_types=1);

require __DIR__ . '/oidc.php';

try {
    gesdoc_start_session();
    $_SESSION = [];
    if (ini_get('session.use_cookies')) {
        $params = session_get_cookie_params();
        setcookie(session_name(), '', [
            'expires' => time() - 42000,
            'path' => $params['path'],
            'domain' => $params['domain'],
            'secure' => $params['secure'],
            'httponly' => $params['httponly'],
            'samesite' => $params['samesite'] ?? 'Lax',
        ]);
    }
    session_destroy();
    header('Location: ' . rtrim((string) gesdoc_config('auth_url', 'https://auth.shalombiladi.com'), '/') . '/', true, 303);
    exit;
} catch (Throwable $error) {
    error_log('GesDoc local logout failed: ' . $error->getMessage());
    gesdoc_error_page(500, 'No se pudo cerrar la sesión local de GesDoc.');
}
