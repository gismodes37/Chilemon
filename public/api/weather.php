<?php
declare(strict_types=1);

/**
 * public/api/weather.php
 * -----------------------------------------------
 * GET  → clima local y propagación HF (cualquier usuario con sesión).
 * POST → guarda la ubicación de la estación (solo admin, con CSRF).
 *
 * Seguridad:
 *   - Requiere sesión activa
 *   - Rate limiting: 30 lecturas/min, 10 escrituras/min
 * -----------------------------------------------
 */

require_once __DIR__ . '/../../config/app.php';
require_once ROOT_PATH . '/app/autoload.php';

use App\Auth\Auth;
use App\Core\Database;
use App\Core\RateLimiter;
use App\Services\WeatherService;

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

/** Termina la petición con una respuesta JSON. */
function weather_respond(int $status, array $payload): never
{
    http_response_code($status);
    echo json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
    exit;
}

/** Campo POST como texto; un arreglo (campo[]=x) se trata como vacío. */
function weather_input(string $field): string
{
    $value = $_POST[$field] ?? '';
    return is_string($value) ? $value : '';
}

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
if ($method !== 'GET' && $method !== 'POST') {
    header('Allow: GET, POST');
    weather_respond(405, ['ok' => false, 'error' => 'Método no permitido']);
}

Auth::startSession();
if (!Auth::isLoggedIn()) {
    weather_respond(401, ['ok' => false, 'error' => 'Unauthorized']);
}

if ($method === 'POST') {
    if (!Auth::isAdmin()) {
        weather_respond(403, ['ok' => false, 'error' => 'Solo un administrador puede cambiar la ubicación.']);
    }
    if (!Auth::validateCsrf(weather_input('csrf_token'))) {
        weather_respond(400, ['ok' => false, 'error' => 'Sesión vencida. Recarga la página.']);
    }
}

$isAdmin = Auth::isAdmin();

// Libera el bloqueo de sesión ANTES de consultar internet: si no, el refresco
// de nodos del mismo usuario quedaría esperando a que responda el clima.
session_write_close();

try {
    $method === 'POST'
        ? RateLimiter::check('api-weather-location', 10, 60)
        : RateLimiter::check('api-weather', 30, 60);
} catch (\RuntimeException $e) {
    weather_respond(429, ['ok' => false, 'error' => $e->getMessage()]);
}

try {
    $service = new WeatherService(Database::getConnection(), DATA_PATH);

    if ($method === 'POST') {
        $location = $service->saveLocation(
            weather_input('lat'),
            weather_input('lng'),
            weather_input('label')
        );
        weather_respond(200, ['ok' => true, 'location' => $location]);
    }

    $report = $service->getReport($service->getLocation());
    if ($report['location'] !== null && !$isAdmin) {
        // La posición exacta solo la necesita quien puede editarla.
        $report['location']['lat'] = round($report['location']['lat'], 2);
        $report['location']['lng'] = round($report['location']['lng'], 2);
    }
    weather_respond(200, $report);
} catch (InvalidArgumentException $e) {
    weather_respond(422, ['ok' => false, 'error' => $e->getMessage()]);
} catch (Throwable $e) {
    // El detalle queda en el log; al navegador solo va un mensaje genérico.
    error_log('[weather.php] ' . $e->getMessage());
    weather_respond(500, ['ok' => false, 'error' => 'No se pudo obtener el clima.']);
}
