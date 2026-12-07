<?php
declare(strict_types=1);

/**
 * public/api/android-download.php
 * -----------------------------------------------
 * Entrega el APK del Companion Android para sideload.
 *
 * Flujo:
 *   1. Valida sesión
 *   2. Busca el APK ya compilado en ubicaciones conocidas del repo
 *   3. Si existe, lo entrega como attachment; si no, devuelve JSON con
 *      un mensaje claro (nunca un 404 crudo)
 *
 * El APK se compila aparte (Android Studio / gradle) y se copia al servidor.
 * Este endpoint no compila nada: solo sirve un archivo.
 */

require_once __DIR__ . '/../../config/app.php';
require_once ROOT_PATH . '/app/autoload.php';

use App\Auth\Auth;

// Validar sesión
Auth::startSession();
if (!Auth::isLoggedIn()) {
    http_response_code(401);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(['success' => false, 'error' => 'Unauthorized']);
    exit;
}

/**
 * Candidatos, en orden de preferencia:
 *   1. Ubicación estable para producción (el APK se copia a mano).
 *   2. Salida de build de Android Studio / gradle (cómodo en desarrollo).
 */
$candidates = [
    ROOT_PATH . '/android/release/chilemon-companion.apk',
];

$releaseDir = ROOT_PATH . '/android/app/build/outputs/apk/release';
$built = glob($releaseDir . '/*.apk') ?: [];
sort($built);
foreach ($built as $apk) {
    $candidates[] = $apk;
}

$apkPath = null;
foreach ($candidates as $candidate) {
    if (is_file($candidate) && is_readable($candidate)) {
        $apkPath = $candidate;
        break;
    }
}

if ($apkPath === null) {
    http_response_code(503);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode([
        'success' => false,
        'error'   => 'El APK de Android todavía no está disponible en este nodo.',
    ]);
    exit;
}

$size = filesize($apkPath);
if ($size === false) {
    http_response_code(503);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(['success' => false, 'error' => 'No se pudo leer el APK.']);
    exit;
}

header('Content-Type: application/vnd.android.package-archive');
header('Content-Disposition: attachment; filename="chilemon-companion.apk"');
header('Content-Length: ' . $size);
header('X-Content-Type-Options: nosniff');

readfile($apkPath);
exit;
