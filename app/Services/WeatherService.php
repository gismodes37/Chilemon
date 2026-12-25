<?php
declare(strict_types=1);

namespace App\Services;

use InvalidArgumentException;
use PDO;

/**
 * Clima local y propagación HF para la tarjeta inferior del dashboard.
 *
 * Fuentes (ambas sin clave):
 *   - Open-Meteo: condiciones actuales y pronóstico (CC BY 4.0, uso no comercial).
 *   - NOAA SWPC:  índice Kp planetario y flujo solar de 10,7 cm (SFI).
 *
 * Reparto de responsabilidades:
 *   - WeatherService: ubicación, qué se consulta y validación de respuestas.
 *   - SourceCache:    descarga, caché y tolerancia a fallos.
 *   - WeatherSummary: interpretación, textos y avisos.
 *
 * No toca Asterisk, el companion ni config/local.php.
 */
final class WeatherService
{
    /** Vigencia de la caché, en segundos. */
    private const WEATHER_TTL = 1800;      // 30 min
    private const PROPAGATION_TTL = 3600;  // 60 min

    private const SETTING_KEY = 'weather_location';

    private const KP_URL = 'https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json';
    private const SFI_URL = 'https://services.swpc.noaa.gov/products/summary/10cm-flux.json';

    private SourceCache $cache;

    /** @var callable(): int */
    private $clock;

    /**
     * @param PDO           $db       Conexión SQLite (tabla app_settings)
     * @param string        $cacheDir Carpeta con permiso de escritura
     * @param callable|null $fetcher  Reemplazo de HTTP para los tests
     * @param callable|null $clock    Reemplazo del reloj para los tests
     */
    public function __construct(
        private PDO $db,
        string $cacheDir,
        ?callable $fetcher = null,
        ?callable $clock = null
    ) {
        $this->cache = new SourceCache($cacheDir, $fetcher);
        $this->clock = $clock ?? static fn(): int => time();
    }

    // ---------------------------------------------------------------
    //  Ubicación
    // ---------------------------------------------------------------

    /**
     * Ubicación configurada, o null si todavía no se definió.
     *
     * @return array{lat: float, lng: float, label: string}|null
     */
    public function getLocation(): ?array
    {
        $this->ensureSettingsTable();
        $stmt = $this->db->prepare('SELECT value FROM app_settings WHERE key = :k');
        $stmt->execute([':k' => self::SETTING_KEY]);
        $data = json_decode((string)$stmt->fetchColumn(), true);

        if (!is_array($data) || !isset($data['lat'], $data['lng'])) {
            return null;
        }

        return [
            'lat'   => (float)$data['lat'],
            'lng'   => (float)$data['lng'],
            'label' => (string)($data['label'] ?? ''),
        ];
    }

    /**
     * Guarda la ubicación de la estación.
     *
     * Se guardan cuatro decimales (~11 m) para respetar el ajuste hecho en el
     * mapa. Hacia Open-Meteo solo salen dos (~1 km), ver forecastUrl().
     *
     * @return array{lat: float, lng: float, label: string}
     * @throws InvalidArgumentException Si los datos no son válidos
     */
    public function saveLocation(string $lat, string $lng, string $label): array
    {
        // Acepta coma decimal, habitual en teclados en español.
        $lat = str_replace(',', '.', trim($lat));
        $lng = str_replace(',', '.', trim($lng));

        if (!is_numeric($lat) || !is_numeric($lng)) {
            throw new InvalidArgumentException('Latitud o longitud inválida.');
        }
        if (abs((float)$lat) > 90 || abs((float)$lng) > 180) {
            throw new InvalidArgumentException('Coordenadas fuera de rango.');
        }

        $label = trim((string)preg_replace('/[\x00-\x1F\x7F]+/u', ' ', $label));
        $location = [
            'lat'   => round((float)$lat, 4),
            'lng'   => round((float)$lng, 4),
            'label' => mb_substr($label, 0, 60),
        ];

        $this->ensureSettingsTable();
        $stmt = $this->db->prepare(
            "INSERT INTO app_settings (key, value, updated_at)
             VALUES (:k, :v, datetime('now'))
             ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at"
        );
        $stmt->execute([
            ':k' => self::SETTING_KEY,
            ':v' => json_encode($location, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR),
        ]);

        // El pronóstico del lugar anterior ya no sirve; evita acumular archivos.
        $this->cache->forget('weather_');

        return $location;
    }

    private function ensureSettingsTable(): void
    {
        $this->db->exec(
            "CREATE TABLE IF NOT EXISTS app_settings (
                key        TEXT PRIMARY KEY,
                value      TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            )"
        );
    }

    // ---------------------------------------------------------------
    //  Informe completo
    // ---------------------------------------------------------------

    /**
     * Datos que consume public/api/weather.php.
     *
     * Se guarda en caché el pronóstico completo y los avisos se calculan en
     * cada lectura: una hora ya pasada nunca genera un aviso.
     *
     * @param array{lat: float, lng: float, label: string}|null $location
     */
    public function getReport(?array $location): array
    {
        $now = ($this->clock)();

        // Kp y SFI son fuentes independientes: si una falla, la otra no se pierde.
        $sources = [
            'kp' => [
                'key'   => 'kp',
                'ttl'   => self::PROPAGATION_TTL,
                'url'   => self::KP_URL,
                'parse' => static fn(?string $body): ?array => self::parseKp($body, $now),
            ],
            'sfi' => [
                'key'   => 'sfi',
                'ttl'   => self::PROPAGATION_TTL,
                'url'   => self::SFI_URL,
                'parse' => self::parseSfi(...),
            ],
        ];

        if ($location !== null) {
            $sources['weather'] = [
                // La ubicación forma parte de la clave: al cambiarla no se
                // muestra el clima del lugar anterior.
                'key'   => sprintf('weather_%.2f_%.2f', $location['lat'], $location['lng']),
                'ttl'   => self::WEATHER_TTL,
                'url'   => self::forecastUrl($location['lat'], $location['lng']),
                'parse' => self::parseForecast(...),
            ];
        }

        $data = $this->cache->load($sources, $now);
        $weather = $data['weather'] ?? null;

        return [
            'ok'          => true,
            'configured'  => $location !== null,
            'location'    => $location,
            'weather'     => $weather === null ? null : WeatherSummary::build($weather['data'], $now) + [
                'age'   => $weather['age'],
                'stale' => $weather['stale'],
            ],
            'propagation' => self::propagation($data['kp'], $data['sfi']),
        ];
    }

    /** Une Kp y SFI; la antigüedad informada es la del dato más viejo. */
    private static function propagation(?array $kpEntry, ?array $sfiEntry): ?array
    {
        $entries = array_filter([$kpEntry, $sfiEntry]);
        if ($entries === []) {
            return null;
        }

        $kp = self::num($kpEntry['data']['kp'] ?? null);
        $sfi = self::num($sfiEntry['data']['sfi'] ?? null);

        return [
            'kp'          => $kp === null ? null : round($kp, 1),
            'kp_time'     => $kpEntry['data']['time'] ?? null,
            'sfi'         => $sfi === null ? null : (int)round($sfi),
            'geomagnetic' => $kp === null ? null : WeatherSummary::geomagneticLabel($kp),
            'hf'          => WeatherSummary::hfOutlook($kp, $sfi),
            'age'         => max($kpEntry['age'] ?? 0, $sfiEntry['age'] ?? 0),
            'stale'       => in_array(true, array_column($entries, 'stale'), true),
        ];
    }

    // ---------------------------------------------------------------
    //  Lectura de las respuestas externas
    // ---------------------------------------------------------------

    private static function forecastUrl(float $lat, float $lng): string
    {
        // Dos decimales (~1 km): alcanza para el pronóstico y no revela la
        // posición exacta del operador a un servicio externo.
        return 'https://api.open-meteo.com/v1/forecast?' . http_build_query([
            'latitude'      => sprintf('%.2f', $lat),
            'longitude'     => sprintf('%.2f', $lng),
            'current'       => 'temperature_2m,apparent_temperature,weather_code,'
                             . 'wind_speed_10m,wind_gusts_10m,wind_direction_10m',
            'hourly'        => 'temperature_2m,precipitation,precipitation_probability,snowfall,'
                             . 'weather_code,wind_gusts_10m,cape',
            'daily'         => 'weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,'
                             . 'precipitation_probability_max,snowfall_sum,wind_gusts_10m_max',
            // Un día extra: así un dato guardado de ayer aún cubre 5 días.
            'forecast_days' => WeatherSummary::FORECAST_DAYS_SHOWN + 2,
            'timezone'      => 'auto',
        ]);
    }

    /**
     * Valida la respuesta de Open-Meteo y la convierte en filas.
     * Devuelve null si falta algo esencial, para no pisar una caché buena.
     */
    private static function parseForecast(?string $body): ?array
    {
        $json = self::decode($body);
        $current = $json['current'] ?? null;
        if (!is_array($current) || self::num($current['temperature_2m'] ?? null) === null) {
            return null;
        }

        $hourly = self::rows($json['hourly'] ?? null);
        $daily = self::rows($json['daily'] ?? null);
        if ($hourly === [] || $daily === []) {
            return null;
        }

        return [
            'utc_offset' => (int)($json['utc_offset_seconds'] ?? 0),
            'current'    => array_map(self::num(...), array_diff_key($current, ['time' => 0, 'interval' => 0])),
            'hourly'     => $hourly,
            'daily'      => $daily,
        ];
    }

    /** Pasa de columnas paralelas a una lista de filas con 'time'. */
    private static function rows(mixed $block): array
    {
        if (!is_array($block) || !is_array($block['time'] ?? null)) {
            return [];
        }
        $rows = [];
        foreach ($block['time'] as $i => $time) {
            $row = ['time' => (string)$time];
            foreach ($block as $field => $values) {
                if ($field !== 'time') {
                    $row[$field] = is_array($values) ? self::num($values[$i] ?? null) : null;
                }
            }
            $rows[] = $row;
        }
        return $rows;
    }

    /**
     * Último índice Kp publicado. NOAA cambió la estructura de este archivo en
     * 2026, así que se aceptan los dos formatos: objetos con claves, o una
     * primera fila con los nombres de columna.
     */
    private static function parseKp(?string $body, int $now): ?array
    {
        $rows = self::decode($body);
        if (isset($rows[0]) && is_array($rows[0]) && array_is_list($rows[0])) {
            $header = $rows[0];
            $kpColumn = array_search('Kp', $header, true);
            $timeColumn = array_search('time_tag', $header, true);
            $rows = array_map(static fn(mixed $row): array => [
                'Kp'       => $row[$kpColumn] ?? null,
                'time_tag' => $row[$timeColumn] ?? null,
            ], array_slice($rows, 1));
        }

        foreach (array_reverse($rows) as $row) {
            $kp = self::num($row['Kp'] ?? null);
            $tag = $row['time_tag'] ?? null;
            $time = is_string($tag) ? strtotime($tag . ' UTC') : false;
            if ($kp !== null && $time !== false) {
                // Un índice de hace más de un día no describe la propagación actual.
                return $now - $time > SourceCache::MAX_STALE ? null : ['kp' => $kp, 'time' => gmdate('H:i', $time)];
            }
        }

        return null;
    }

    private static function parseSfi(?string $body): ?array
    {
        $flux = self::decode($body);
        $flux = isset($flux[0]) && is_array($flux[0]) ? $flux[0] : $flux;
        $sfi = self::num($flux['flux'] ?? $flux['Flux'] ?? null);

        return $sfi === null ? null : ['sfi' => $sfi];
    }

    private static function decode(?string $body): array
    {
        // Los servidores de NOAA a veces agregan bytes nulos al final.
        $json = $body === null ? null : json_decode(rtrim($body, "\0 \r\n\t"), true);
        return is_array($json) ? $json : [];
    }

    private static function num(mixed $value): ?float
    {
        return is_numeric($value) ? (float)$value : null;
    }
}
