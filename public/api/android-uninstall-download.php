<?php
declare(strict_types=1);

/**
 * public/api/android-uninstall-download.php
 * -----------------------------------------------
 * Entrega el APK desinstalador del Companion Android.
 *
 * El desinstalador es una app mínima que abre el diálogo de desinstalación del
 * sistema para `com.chilemon.companion`. Es el equivalente Android del
 * companion-uninstall.php de Windows.
 *
 * Flujo:
 *   1. Valida sesión
 *   2. Busca el APK ya compilado en ubicaciones conocidas del repo
 *   3. Si existe, lo entrega como attachment; si no, JSON con mensaje claro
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
 *   2. Salidas de build de Android Studio / gradle (cómodo en desarrollo).
 */
$candidates = [
    ROOT_PATH . '/android/release/chilemon-companion-uninstaller.apk',
];

$buildDirs = [
    ROOT_PATH . '/android/uninstaller/build/outputs/apk/release',
    ROOT_PATH . '/android/uninstaller/build/outputs/apk/debug',
];
foreach ($buildDirs as $dir) {
    $built = glob($dir . '/*.apk') ?: [];
    sort($built);
    foreach ($built as $apk) {
        $candidates[] = $apk;
    }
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
        'error'   => 'El desinstalador Android todavía no está disponible en este nodo.',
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
header('Content-Disposition: attachment; filename="chilemon-companion-uninstall.apk"');
header('Content-Length: ' . $size);
header('X-Content-Type-Options: nosniff');

readfile($apkPath);
exit;
