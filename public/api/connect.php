<?php
declare(strict_types=1);

/**
 * public/api/connect.php
 * -----------------------------------------------
 * Conecta un nodo remoto al nodo local vía Asterisk.
 *
 * Flujo:
 *   1. Valida sesión y CSRF
 *   2. AslRptService::connect($node) → chilemon-rpt connect <nodeId> <node>
 *   3. Espera a que Asterisk informe el enlace
 *   4. Registra evento en SQLite: connect o connect_failed
 *   5. Retorna JSON {success, node, linked}
 * -----------------------------------------------
 */

require_once __DIR__ . '/../../config/app.php';
require_once ROOT_PATH . '/app/autoload.php';

use App\Auth\Auth;
use App\Services\AslRptService;
use App\Services\EchoLinkService;
use App\Core\RateLimiter;

header('Content-Type: application/json; charset=utf-8');

// Validar sesión
Auth::startSession();
if (!Auth::isLoggedIn()) {
    http_response_code(401);
    echo json_encode(['success' => false, 'error' => 'Unauthorized']);
    exit;
}

// Requerir rol admin: conectar/desconectar nodos afecta la red de radio
Auth::requireAdmin();

// Validar CSRF
$token = (string)($_POST['csrf_token'] ?? '');
if (!Auth::validateCsrf($token)) {
    http_response_code(400);
    echo json_encode(['success' => false, 'error' => 'Bad Request']);
    exit;
}

// Rate limiting: 20 connect requests per minute
try {
    RateLimiter::check('api-connect', 20, 60);
} catch (\RuntimeException $e) {
    http_response_code(429);
    echo json_encode(['success' => false, 'error' => $e->getMessage()], JSON_UNESCAPED_UNICODE);
    exit;
}

// Validar parámetro node — solo dígitos
$node = trim((string)($_POST['node'] ?? ''));
if ($node === '' || !ctype_digit($node)) {
    http_response_code(400);
    echo json_encode(['success' => false, 'error' => 'Parámetro node inválido']);
    exit;
}

// Whitelist check: si NODE_WHITELIST está definida y no está vacía, solo esos nodos
$whitelist = defined('NODE_WHITELIST') && is_array(NODE_WHITELIST) ? NODE_WHITELIST : [];
if (!empty($whitelist) && !in_array($node, $whitelist, true)) {
    http_response_code(403);
    echo json_encode(['success' => false, 'error' => 'Nodo no autorizado'], JSON_UNESCAPED_UNICODE);
    exit;
}

// Un nodo EchoLink no conecta si el módulo no está cargado: avisar antes.
if (EchoLinkService::isEchoLinkNode($node)) {
    try {
        $echoLinkReady = (new EchoLinkService((string) ASL_NODE))->status()['loaded'];
    } catch (Throwable $e) {
        // Wrapper antiguo o sin respuesta: la espera del enlace decide.
        error_log('[connect.php] EchoLink status: ' . $e->getMessage());
        $echoLinkReady = true;
    }
    if (!$echoLinkReady) {
        http_response_code(409);
        echo json_encode([
            'success' => false,
            'error' => 'EchoLink no está activo en este nodo. Configúralo en Accesos rápidos → EchoLink → Configurar cuenta.',
        ], JSON_UNESCAPED_UNICODE);
        exit;
    }
}

try {
    // Ejecutar conexión real en Asterisk
    $svc = new AslRptService();
    $svc->connect($node);

    // Soltar la sesión: la espera no debe bloquear el resto del panel.
    $username = Auth::getUsername() ?: 'system';
    session_write_close();

    try {
        $linked = $svc->waitForLink($node);
    } catch (Throwable $e) {
        error_log('[connect.php] Link check: ' . $e->getMessage());
        $linked = null; // se envió la orden, pero no se pudo comprobar
    }

    // Registrar evento en SQLite para actividad reciente.
    // Schema real (install/sql): node_number / details — NOT node_id / username.
    try {
        $db = \App\Core\Database::getConnection();
        $db->exec("
            CREATE TABLE IF NOT EXISTS node_events (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                node_number TEXT NOT NULL,
                event_type  TEXT NOT NULL,
                details     TEXT,
                created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        ");
        $stmt = $db->prepare(
            "INSERT INTO node_events (node_number, event_type, details, created_at)
             VALUES (:node, :type, :details, datetime('now'))"
        );
        $stmt->execute([
            ':node' => $node,
            ':type' => $linked === false ? 'connect_failed' : 'connect',
            ':details' => 'user=' . $username,
        ]);
    } catch (Throwable $dbEx) {
        error_log('[connect.php] SQLite error: ' . $dbEx->getMessage());
    }

    echo json_encode(['success' => true, 'node' => $node, 'linked' => $linked]);

} catch (Throwable $e) {
    error_log('[connect.php] Asterisk error: ' . $e->getMessage());
    http_response_code(500);
    echo json_encode(['success' => false, 'error' => $e->getMessage()]);
}
