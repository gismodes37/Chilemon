<?php
declare(strict_types=1);

require_once __DIR__ . '/../../../config/app.php';
require_once ROOT_PATH . '/app/Auth/Auth.php';
require_once ROOT_PATH . '/app/Core/Database.php';
require_once ROOT_PATH . '/app/Core/RateLimiter.php';
require_once ROOT_PATH . '/app/Services/FavoriteStore.php';

use App\Auth\Auth;
use App\Core\Database;
use App\Core\RateLimiter;
use App\Services\FavoriteStore;

header('Content-Type: application/json; charset=utf-8');

Auth::startSession();
if (!Auth::isLoggedIn()) {
    http_response_code(401);
    echo json_encode(['success' => false, 'error' => 'Unauthorized']);
    exit;
}

$token = (string)($_POST['csrf_token'] ?? '');
if (!Auth::validateCsrf($token)) {
    http_response_code(400);
    echo json_encode(['success' => false, 'error' => 'Bad Request']);
    exit;
}

// Rate limiting: 20 favorites writes per minute
try {
    RateLimiter::check('api-favorites-save', 20, 60);
} catch (\RuntimeException $e) {
    http_response_code(429);
    echo json_encode(['success' => false, 'error' => $e->getMessage()], JSON_UNESCAPED_UNICODE);
    exit;
}

$node = trim((string)($_POST['node_id'] ?? ''));
// Set when an existing favorite is being edited: its id before the change.
$original = trim((string)($_POST['original_node_id'] ?? ''));
$alias = trim((string)($_POST['alias'] ?? ''));
$desc = trim((string)($_POST['description'] ?? ''));

// sanitización razonable (números y letras para soportar distintos formatos)
$node = preg_replace('/[^0-9A-Za-z_-]/', '', $node);
if ($node === '' || strlen($node) < 3 || strlen($node) > 20) {
    http_response_code(400);
    echo json_encode(['success' => false, 'error' => 'Nodo inválido']);
    exit;
}

if ($alias !== '') {
    $alias = substr($alias, 0, 60);
}
if ($desc !== '') {
    $desc = substr($desc, 0, 500); // límite sano para UI
}

try {
    $db = Database::getConnection();
    $uid = Auth::getUserId();

    if (!(new FavoriteStore($db))->save($uid, $node, $alias, $desc, $original)) {
        http_response_code(409);
        echo json_encode(['success' => false, 'error' => "El nodo {$node} ya está en tus favoritos"], JSON_UNESCAPED_UNICODE);
        exit;
    }

    echo json_encode(['success' => true, 'node_id' => $node], JSON_UNESCAPED_UNICODE);
} catch (Throwable $e) {
    http_response_code(500);
    echo json_encode(['success' => false, 'error' => $e->getMessage()]);
}