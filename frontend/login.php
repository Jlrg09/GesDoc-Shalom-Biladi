<?php
declare(strict_types=1);

require __DIR__ . '/oidc.php';

try {
    gesdoc_start_session();
    $_SESSION['gesdoc_next'] = gesdoc_safe_next($_GET['next'] ?? '/');
    unset(
        $_SESSION['gesdoc_access_token'],
        $_SESSION['gesdoc_access_token_expires_at'],
        $_SESSION['gesdoc_sub'],
        $_SESSION['gesdoc_name'],
        $_SESSION['gesdoc_email']
    );

    $client = gesdoc_oidc_client();
    $client->authenticate();
} catch (Throwable $error) {
    error_log('GesDoc OIDC authorization failed: ' . $error->getMessage());
    gesdoc_error_page(503, 'El inicio de sesión OIDC no está disponible. Contacta al administrador.');
}
