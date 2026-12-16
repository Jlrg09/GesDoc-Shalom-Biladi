<?php
declare(strict_types=1);

require __DIR__ . '/oidc.php';

try {
    gesdoc_start_session();
    $issuer = (string) gesdoc_config('oidc_issuer', 'https://auth.shalombiladi.com');
    if (isset($_GET['error'])) {
        gesdoc_error_page(401, 'El acceso fue cancelado o rechazado por Auth.');
    }
    if (
        !isset($_GET['code'], $_GET['state'], $_GET['iss'])
        || !is_string($_GET['iss'])
        || !hash_equals($issuer, $_GET['iss'])
    ) {
        gesdoc_error_page(400, 'La respuesta OIDC está incompleta o el issuer no es válido.');
    }

    $client = gesdoc_oidc_client();
    if (!$client->authenticate()) {
        gesdoc_error_page(401, 'No se pudo completar la autenticación OIDC.');
    }

    $claims = $client->getVerifiedClaims();
    $subject = $claims->sub ?? null;
    $audience = $claims->aud ?? null;
    $clientId = (string) gesdoc_config('oidc_client_id', '');
    $audienceValid = $audience === $clientId
        || (is_array($audience) && in_array($clientId, $audience, true));
    $idTokenHeader = $client->getIdTokenHeader();
    if (
        !is_string($subject)
        || $subject === ''
        || ($claims->iss ?? null) !== $issuer
        || !$audienceValid
        || !is_object($idTokenHeader)
        || ($idTokenHeader->alg ?? null) !== 'RS256'
        || !is_int($claims->exp ?? null)
        || $claims->exp < time() - 60
        || !is_int($claims->iat ?? null)
        || $claims->iat > time() + 60
        || !is_string($claims->nonce ?? null)
        || $claims->nonce === ''
        || !is_string($client->getAccessToken())
        || $client->getAccessToken() === ''
    ) {
        gesdoc_error_page(401, 'El id_token no contiene claims OIDC válidos.');
    }

    $userInfo = $client->requestUserInfo();
    if (!is_object($userInfo) || !isset($userInfo->sub) || !is_string($userInfo->sub)
        || !hash_equals($subject, $userInfo->sub)) {
        gesdoc_error_page(401, 'La identidad de UserInfo no coincide con el id_token.');
    }

    $tokenResponse = $client->getTokenResponse();
    $expiresIn = is_object($tokenResponse) && isset($tokenResponse->expires_in)
        ? filter_var($tokenResponse->expires_in, FILTER_VALIDATE_INT)
        : false;
    if ($expiresIn === false || $expiresIn < 1) {
        gesdoc_error_page(401, 'Auth no devolvió una expiración válida del access token.');
    }

    $next = gesdoc_safe_next($_SESSION['gesdoc_next'] ?? '/');
    unset(
        $_SESSION['openid_connect_code_verifier'],
        $_SESSION['openid_connect_state'],
        $_SESSION['openid_connect_nonce']
    );
    if (!session_regenerate_id(true)) {
        throw new RuntimeException('No fue posible renovar el identificador de sesión.');
    }
    $_SESSION['gesdoc_access_token'] = $client->getAccessToken();
    $_SESSION['gesdoc_access_token_expires_at'] = time() + $expiresIn;
    $_SESSION['gesdoc_sub'] = $subject;
    $_SESSION['gesdoc_name'] = is_string($userInfo->name ?? null) ? $userInfo->name : '';
    $_SESSION['gesdoc_email'] = is_string($userInfo->email ?? null) ? $userInfo->email : '';
    unset($_SESSION['gesdoc_next']);
    session_write_close();

    header('Location: ' . $next, true, 303);
    exit;
} catch (Throwable $error) {
    error_log('GesDoc OIDC callback failed: ' . $error->getMessage());
    gesdoc_error_page(401, 'No se pudo validar la respuesta de Auth. Inicia el acceso nuevamente.');
}
