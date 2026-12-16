<?php
declare(strict_types=1);

$localConfig = is_file(__DIR__ . '/config.php') ? require __DIR__ . '/config.php' : [];
$localConfig = is_array($localConfig) ? $localConfig : [];
$apiBase = rtrim($localConfig['api_base'] ?? getenv('GESDOC_API_BASE') ?: '/api', '/');
$authUrl = rtrim($localConfig['auth_url'] ?? getenv('GESDOC_AUTH_URL') ?: 'https://auth.shalombiladi.com', '/');
$appUrl = rtrim($localConfig['app_url'] ?? getenv('GESDOC_APP_URL') ?: 'https://gestion.shalombiladi.com', '/');

header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: strict-origin-when-cross-origin');
header('X-Frame-Options: DENY');
header('Cache-Control: no-store, no-cache, must-revalidate, max-age=0');
header('Pragma: no-cache');
header('Expires: 0');
?>
<!doctype html>
<html lang="es">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="theme-color" content="#FF8800">
    <title>GesDoc | Shalom Biladi</title>
    <link rel="stylesheet" href="assets/css/app.css?v=<?= filemtime(__DIR__ . '/assets/css/app.css') ?>">
    <script>
        window.GESDOC_CONFIG = <?= json_encode(
            ['apiBase' => $apiBase, 'authUrl' => $authUrl, 'appUrl' => $appUrl, 'loginUrl' => '/login.php'],
            JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT
        ) ?>;
    </script>
    <script src="assets/js/app.js?v=<?= filemtime(__DIR__ . '/assets/js/app.js') ?>" defer></script>
</head>
<body>
    <div class="app-shell">
        <aside class="sidebar" id="sidebar">
            <a class="brand" href="#" aria-label="GesDoc, inicio">
                <span class="brand-mark">S</span>
                <span><strong>SHALOM</strong><small>GESDOC</small></span>
            </a>
            <div class="user-summary" id="user-summary" hidden></div>
            <nav id="main-nav" aria-label="Navegación principal"></nav>
            <a class="logout-link" href="/logout.php" id="logout-link">Salir de GesDoc</a>
        </aside>
        <button class="sidebar-backdrop" id="sidebar-backdrop" type="button" aria-label="Cerrar menú" hidden></button>
        <main class="main-content">
            <header class="topbar">
                <button class="menu-toggle" id="menu-toggle" aria-label="Abrir menú" aria-expanded="false">☰</button>
                <div class="topbar-heading">
                    <p class="eyebrow" id="page-section-title">GesDoc</p>
                    <h1 id="page-title">SHALOM CONSTRUCTOR S.A.S.</h1>
                    <div class="topbar-person-meta">
                        <p class="topbar-description" id="page-description" hidden></p>
                        <span class="badge" id="page-status" hidden></span>
                    </div>
                </div>
                <div class="topbar-actions" id="topbar-actions">
                    <button class="collaborator-theme" type="button" id="collaborator-theme" hidden
                        aria-label="Cambiar tema" title="Cambiar tema">◐</button>
                    <button class="notification-toggle" id="notification-toggle" type="button"
                        aria-label="Notificaciones" aria-haspopup="dialog" aria-expanded="false"
                        aria-controls="notification-panel" disabled>
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                            <path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"></path>
                        </svg>
                        <span class="notification-count" id="notification-count" hidden></span>
                    </button>
                    <span class="topbar-mark">SB</span>
                    <section class="notification-panel" id="notification-panel"
                        role="dialog" aria-label="Notificaciones" hidden>
                        <div class="notification-panel-heading">
                            <h2>Notificaciones</h2>
                            <button class="notification-read-all" id="notification-read-all" type="button">
                                Marcar todas leídas
                            </button>
                        </div>
                        <div class="notification-list" id="notification-list" aria-live="polite">
                            <p class="notification-empty">Cargando notificaciones…</p>
                        </div>
                    </section>
                </div>
            </header>
            <div id="app-content" aria-live="polite">
                <div class="loading"><span class="spinner"></span><p>Validando sesión segura…</p></div>
            </div>
            <div class="toast-region" id="toast-region" aria-live="assertive"></div>
        </main>
    </div>
</body>
</html>
