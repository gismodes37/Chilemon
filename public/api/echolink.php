<?php
declare(strict_types=1);

/**
 * public/api/echolink.php
 * -----------------------------------------------
 * EchoLink account of this node. Admin only.
 *
 * GET                  → current account and module state, never the password
 * POST action=save     → writes the account and loads the module
 * POST action=disable  → unloads the module and keeps the account
 */

require_once __DIR__ . '/../../config/app.php';
require_once ROOT_PATH . '/app/autoload.php';

use App\Auth\Auth;
use App\Core\RateLimiter;
use App\Services\EchoLinkException;
use App\Services\EchoLinkService;

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

Auth::startSession();
if (!Auth::isLoggedIn()) {
    http_response_code(401);
    echo json_encode(['success' => false, 'error' => 'Unauthorized']);
    exit;
}

Auth::requireAdmin();

$isPost = ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'POST';

if ($isPost) {
    $token = (string)($_POST['csrf_token'] ?? '');
    if (!Auth::validateCsrf($token)) {
        http_response_code(400);
        echo json_encode(['success' => false, 'error' => 'Bad Request']);
        exit;
    }

    try {
        RateLimiter::check('api-echolink', 10, 60);
    } catch (\RuntimeException $e) {
        http_response_code(429);
        echo json_encode(['success' => false, 'error' => $e->getMessage()], JSON_UNESCAPED_UNICODE);
        exit;
    }
}

try {
    $service = new EchoLinkService((string) ASL_NODE);

    if (!$isPost) {
        $result = $service->status();
    } elseif (($_POST['action'] ?? '') === 'save') {
        $account = [];
        foreach (EchoLinkService::FIELDS as $field) {
            $value = $_POST[$field] ?? '';
            $account[$field] = is_string($value) ? trim($value) : '';
        }
        $account['call'] = strtoupper($account['call']);
        $result = $service->save($account);
    } elseif (($_POST['action'] ?? '') === 'disable') {
        $result = $service->disable();
    } else {
        throw new EchoLinkException('Acción no reconocida.');
    }

    echo json_encode(['success' => true] + $result, JSON_UNESCAPED_UNICODE);
} catch (EchoLinkException $e) {
    http_response_code(400);
    echo json_encode(['success' => false, 'error' => $e->getMessage()], JSON_UNESCAPED_UNICODE);
} catch (Throwable $e) {
    error_log('[echolink.php] ' . $e->getMessage());
    http_response_code(500);
    echo json_encode(['success' => false, 'error' => 'No se pudo consultar EchoLink en el nodo.'], JSON_UNESCAPED_UNICODE);
}
