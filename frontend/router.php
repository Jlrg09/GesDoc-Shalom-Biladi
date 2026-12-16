<?php
$path = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
if (is_string($path) && preg_match('#^/api(?:/|$)#', $path)) {
    require __DIR__ . '/api-proxy.php';
    return true;
}

return false;
