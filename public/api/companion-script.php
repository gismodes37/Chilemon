<?php
declare(strict_types=1);

/**
 * public/api/companion-script.php
 * -----------------------------------------------
 * Delivers start-companion.bat or stop-companion.bat for the Windows PC.
 *
 * The dashboard runs on the Pi and cannot start or stop anything on the PC, so
 * it only serves the file. The scripts contain no secret.
 */

require_once __DIR__ . '/../../config/app.php';
require_once ROOT_PATH . '/app/autoload.php';

use App\Auth\Auth;
use App\Companion\CompanionScripts;

Auth::startSession();
if (!Auth::isLoggedIn()) {
    http_response_code(401);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(['success' => false, 'error' => 'Unauthorized']);
    exit;
}

$file = $_GET['file'] ?? '';
$file = is_string($file) ? $file : '';

try {
    $script = (new CompanionScripts(ROOT_PATH . '/companion'))->read($file);
} catch (\RuntimeException) {
    http_response_code(500);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(['success' => false, 'error' => 'Companion script is unavailable.']);
    exit;
}

if ($script === null) {
    http_response_code(404);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(['success' => false, 'error' => 'Unknown companion script.']);
    exit;
}

header('Content-Type: application/octet-stream');
header('Content-Disposition: attachment; filename="' . $file . '"');
header('Content-Length: ' . (string) strlen($script));
header('X-Content-Type-Options: nosniff');
echo $script;
exit;
