<?php
declare(strict_types=1);

namespace App\Services;

use Throwable;

/**
 * Caché en disco para fuentes HTTP externas que pueden fallar.
 *
 * Si una fuente no responde se entrega su último dato válido, marcado como
 * "stale", y no se vuelve a consultar hasta que pase RETRY_AFTER.
 */
final class SourceCache
{
    /** Tras un fallo se espera este tiempo antes de volver a consultar. */
    private const RETRY_AFTER = 300;     // 5 min

    /** Pasado este tiempo un dato guardado ya no se entrega. */
    public const MAX_STALE = 86400;      // 24 h

    /** Límite total de la consulta externa, en segundos. */
    private const HTTP_TIMEOUT = 4;

    /** Tamaño máximo aceptado por respuesta: las reales no llegan a 30 KB. */
    private const MAX_BYTES = 1048576;   // 1 MB

    /** @var callable(array<string, string>): array<string, ?string> */
    private $fetcher;

    /**
     * @param string        $dir     Carpeta con permiso de escritura
     * @param callable|null $fetcher Reemplazo de HTTP para los tests
     */
    public function __construct(private string $dir, ?callable $fetcher = null)
    {
        $this->fetcher = $fetcher ?? self::httpFetch(...);
    }

    /**
     * Resuelve cada fuente desde caché y consulta en paralelo solo las vencidas.
     *
     * @param array<string, array{key: string, ttl: int, url: string, parse: callable(?string): ?array}> $sources
     * @return array<string, array{data: array, age: int, stale: bool}|null>
     */
    public function load(array $sources, int $now): array
    {
        $entries = [];
        $pending = [];

        foreach ($sources as $name => $source) {
            $entry = $this->read($source['key']);
            $fresh = $entry['data'] !== null && ($now - $entry['fetched_at']) < $source['ttl'];
            $waiting = ($now - $entry['tried_at']) < self::RETRY_AFTER;

            if (!$fresh && !$waiting) {
                $pending[$name] = $source['url'];
                // Marcar el intento antes de consultar evita que varias
                // pestañas lancen la misma petición a la vez.
                $entry['tried_at'] = $now;
                $this->write($source['key'], $entry);
            }
            $entries[$name] = $entry;
        }

        foreach ($this->fetch($pending) as $name => $body) {
            // Una respuesta inválida no reemplaza el último dato bueno.
            $data = $sources[$name]['parse']($body);
            if ($data !== null) {
                $entries[$name] = ['data' => $data, 'fetched_at' => $now, 'tried_at' => $now];
                $this->write($sources[$name]['key'], $entries[$name]);
            }
        }

        $result = [];
        foreach ($entries as $name => $entry) {
            $age = $now - $entry['fetched_at'];
            $result[$name] = ($entry['data'] === null || $age > self::MAX_STALE) ? null : [
                'data'  => $entry['data'],
                'age'   => $age,
                'stale' => $age >= $sources[$name]['ttl'],
            ];
        }

        return $result;
    }

    /** Borra las entradas cuya clave empieza con $prefix. */
    public function forget(string $prefix): void
    {
        foreach (glob(substr($this->path($prefix), 0, -5) . '*.json') ?: [] as $file) {
            @unlink($file);
        }
    }

    /**
     * @param array<string, string> $urls
     * @return array<string, ?string> Una entrada por cada URL pedida
     */
    private function fetch(array $urls): array
    {
        if ($urls === []) {
            return [];
        }
        try {
            $bodies = ($this->fetcher)($urls);
        } catch (Throwable $e) {
            error_log('[SourceCache] ' . $e->getMessage());
            $bodies = [];
        }
        return array_map(static fn(string $name): ?string => $bodies[$name] ?? null, array_combine(array_keys($urls), array_keys($urls)));
    }

    /** @return array{data: ?array, fetched_at: int, tried_at: int} */
    private function read(string $key): array
    {
        $raw = @file_get_contents($this->path($key));
        $entry = $raw === false ? null : json_decode($raw, true);

        return [
            'data'       => is_array($entry['data'] ?? null) ? $entry['data'] : null,
            'fetched_at' => (int)($entry['fetched_at'] ?? 0),
            'tried_at'   => (int)($entry['tried_at'] ?? 0),
        ];
    }

    /** Escritura atómica: un corte de energía no deja un JSON a medias. */
    private function write(string $key, array $entry): void
    {
        $path = $this->path($key);
        $tmp = $path . '.' . bin2hex(random_bytes(4)) . '.tmp';
        $json = json_encode($entry, JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION);

        if ($json === false || @file_put_contents($tmp, $json) === false) {
            error_log('[SourceCache] No se pudo escribir la caché en ' . $this->dir);
            return;
        }
        if (!@rename($tmp, $path)) {
            @unlink($tmp);
        }
    }

    private function path(string $key): string
    {
        return rtrim($this->dir, '/\\') . '/cache_' . preg_replace('/[^a-z0-9_.-]/i', '', $key) . '.json';
    }

    /**
     * Descarga varias URLs en paralelo con un único límite de tiempo.
     *
     * Solo HTTPS, con verificación de certificado (activa por defecto en
     * cURL), sin seguir redirecciones y con tamaño máximo.
     *
     * @param array<string, string> $urls
     * @return array<string, ?string> Cuerpo de cada respuesta 200, o null
     */
    private static function httpFetch(array $urls): array
    {
        $multi = curl_multi_init();
        $handles = [];

        foreach ($urls as $id => $url) {
            $ch = curl_init($url);
            if ($ch === false) {
                continue;
            }
            curl_setopt_array($ch, [
                CURLOPT_RETURNTRANSFER   => true,
                CURLOPT_PROTOCOLS        => CURLPROTO_HTTPS,
                CURLOPT_FOLLOWLOCATION   => false,
                CURLOPT_CONNECTTIMEOUT   => 3,
                CURLOPT_TIMEOUT          => self::HTTP_TIMEOUT,
                CURLOPT_USERAGENT        => 'ChileMon/' . (defined('APP_VERSION') ? APP_VERSION : 'dev'),
                CURLOPT_NOPROGRESS       => false,
                // Devolver distinto de cero corta la descarga.
                CURLOPT_PROGRESSFUNCTION => static fn($ch, int $total, int $received): int => $received > self::MAX_BYTES ? 1 : 0,
            ]);
            curl_multi_add_handle($multi, $ch);
            $handles[$id] = $ch;
        }

        do {
            $status = curl_multi_exec($multi, $running);
            if ($running) {
                curl_multi_select($multi, 0.5);
            }
        } while ($running && $status === CURLM_OK);

        // Con curl_multi, curl_errno() solo es válido después de leer los avisos.
        do {
            $info = curl_multi_info_read($multi);
        } while ($info !== false);

        $bodies = [];
        foreach ($handles as $id => $ch) {
            $code = (int)curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
            $complete = curl_errno($ch) === CURLE_OK;
            $bodies[$id] = $complete && $code === 200 ? (string)curl_multi_getcontent($ch) : null;
            if ($bodies[$id] === null) {
                error_log("[SourceCache] {$id}: HTTP {$code} " . curl_error($ch));
            }
            curl_multi_remove_handle($multi, $ch);
        }
        curl_multi_close($multi);

        return $bodies;
    }
}
