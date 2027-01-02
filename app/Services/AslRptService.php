<?php
declare(strict_types=1);

namespace App\Services;

use RuntimeException;

/**
 * AslRptService — Wrapper PHP para chilemon-rpt.
 */
final class AslRptService
{
    private const ALLOWED = [
        'stats',
        'nodes',
        'connect',
        'disconnect'
    ];

    private string $wrapper;
    private string $nodeId;

    public function __construct(
        string $wrapperPath = '/usr/local/bin/chilemon-rpt',
        string $nodeId      = ''
    ) {
        $this->wrapper = $wrapperPath;
        $this->nodeId  = $nodeId !== ''
            ? $nodeId
            : (defined('ASL_NODE') ? (string) ASL_NODE : (string)(getenv('CHILEMON_NODE') ?: ''));
            if ($this->nodeId === '') {
            throw new RuntimeException('Nodo local no configurado en ChileMon.');
            }
    }

    public function stats(): string
    {
        return $this->run('stats');
    }

    public function nodes(): string
    {
        return $this->run('nodes');
    }

    public function connect(string $remoteNode): bool
    {
        $this->run('connect', $remoteNode);
        return true;
    }

    /**
     * Waits until $remoteNode is really linked: `rpt fun` succeeds even when the
     * link never comes up.
     */
    public function waitForLink(string $remoteNode): bool
    {
        // The Windows mock always reports the same nodes.
        if (PHP_OS_FAMILY === 'Windows') {
            return true;
        }

        return self::awaitLink(fn(): string => self::linkState($remoteNode, $this->stats(), $this->nodes()));
    }

    /**
     * EchoLink stations can take well over ten seconds to answer, so a link that
     * is being set up gets $connectingMs; one that is not even listed, $absentMs.
     *
     * @param \Closure(): string $state returns a linkState() value
     */
    public static function awaitLink(
        \Closure $state,
        int $absentMs = 6000,
        int $connectingMs = 20000,
        int $pollMs = 500
    ): bool {
        $start = hrtime(true);
        do {
            usleep($pollMs * 1000);
            $current = $state();
            if ($current === 'linked') {
                return true;
            }
            $elapsedMs = (hrtime(true) - $start) / 1_000_000;
        } while ($elapsedMs < ($current === 'connecting' ? $connectingMs : $absentMs));

        return false;
    }

    /** @return string linked, connecting or absent */
    public static function linkState(string $remoteNode, string $rawStats, string $rawNodes): string
    {
        if (!in_array($remoteNode, self::parseDirectNodesFromStats($rawStats), true)) {
            return 'absent';
        }

        return in_array($remoteNode, self::parseConnectingNodes($rawStats, $rawNodes), true) ? 'connecting' : 'linked';
    }

    /**
     * Direct links that are still being set up. `rpt stats` lists them like any
     * other; `rpt nodes` marks them with a C prefix.
     *
     * @return list<string>
     */
    public static function parseConnectingNodes(string $rawStats, string $rawNodes): array
    {
        preg_match_all('/(?<![A-Za-z0-9])C(\d+)/', $rawNodes, $matches);

        return array_values(array_intersect(self::parseDirectNodesFromStats($rawStats), $matches[1]));
    }

    public function disconnect(string $remoteNode): string
    {
        return $this->run('disconnect', $remoteNode);
    }

    /**
     * Parsea output simple de "rpt nodes" → array de IDs numéricos sin prefijo T/R/L.
     * Ejemplo entrada: "T1001, T2450, T52764"
     * Ejemplo salida:  ["1001", "2450", "52764"]
     */
    public static function parseNodes(string $raw): array
    {
        $nodes = [];
        // Dividir por comas, saltos de línea o espacios
        foreach (preg_split('/[\r\n, \t]+/', $raw) as $token) {
            $token = trim($token);
            if ($token === '' || $token === '<NONE>' || stripos($token, 'CONNECTED NODES') !== false) {
                continue;
            }

            // Limpiar cualquier prefijo que no sea dígito (T, C, M, etc.)
            $nodeId = preg_replace('/^[^0-9]+/', '', $token);
            if ($nodeId !== '' && ctype_digit($nodeId)) {
                $nodes[] = $nodeId;
            }
        }
        return array_values(array_unique($nodes));
    }

    /**
     * Parsea rpt stats buscando la línea "Nodes currently connected to us":
     * Ejemplo: "Nodes currently connected to us..................: T1001, T54614"
     * Devuelve array de IDs numéricos limpios.
     */
    public static function parseDirectNodesFromStats(string $raw): array
    {
        $matches = [];
        // Long lists continue on lines that start with just a colon.
        if (!preg_match('/Nodes currently connected to us\.{3,}:[ \t]*([^\r\n]*(?:\R[ \t]*:[^\r\n]*)*)/i', $raw, $matches)) {
            return [];
        }

        $value = trim((string)($matches[1] ?? ''));
        if ($value === '' || strtoupper($value) === 'N/A' || strtoupper($value) === '<NONE>') {
            return [];
        }

        $nodes = [];
        foreach (preg_split('/[\s,:]+/', $value) as $token) {
            $token = trim($token);
            if ($token === '') {
                continue;
            }

            // Limpiar cualquier prefijo que no sea dígito al inicio (T, C, M, etc.)
            $nodeId = preg_replace('/^[^0-9]+/', '', $token);
            if ($nodeId !== '' && ctype_digit($nodeId)) {
                $nodes[] = $nodeId;
            }
        }

        return array_values(array_unique($nodes));
    }

    /**
     * Parsea líneas tipo:
     *   "System...........................................: ENABLED"
     */
    public static function parseKeyValueDots(string $raw): array
    {
        $data  = [];
        $lines = preg_split('/\r\n|\r|\n/', $raw);

        foreach ($lines as $line) {
            if (strpos($line, '...') === false || strpos($line, ':') === false) {
                continue;
            }

            $parts = preg_split('/\.{3,}:\s*/', $line, 2);
            if (!$parts || count($parts) < 2) {
                continue;
            }

            $k = trim($parts[0]);
            $v = trim($parts[1]);
            if ($k !== '') {
                $data[$k] = $v;
            }
        }

        return $data;
    }

    /**
     * Parsea rpt stats enfocado en indicadores de actividad RX/TX.
     *
     * Campos extraídos:
     *   - Signal on input  → rx (bool)
     *   - TX time today    → tx_time_today (int, en segundos)
     *   - Keyups today     → keyups_today (int)
     *
     * @return array{
     *   rx: bool,
     *   tx_time_today: int,
     *   tx_time_raw: string,
     *   keyups_today: int,
     *   signal_raw: string,
     *   timestamp: int
     * }
     */
    public static function parseActivity(string $rawStats): array
    {
        $kv = self::parseKeyValueDots($rawStats);

        // --- Signal on input → RX ---
        $signalRaw = $kv['Signal on input'] ?? '';
        $rx = false;
        if ($signalRaw !== '') {
            $upper = strtoupper(trim($signalRaw));
            // "YES", cualquier número > 0, o texto distinto de "NO"/"0"/vacío
            $rx = ($upper === 'YES')
                || (is_numeric($signalRaw) && (int)$signalRaw > 0)
                || ($upper !== 'NO' && $upper !== '0' && $upper !== '');
        }

        // --- TX time today → segundos ---
        $txRaw = $kv['TX time today'] ?? '';
        $txSeconds = self::parseTimeToSeconds($txRaw);

        // --- Keyups today ---
        $keyupsRaw = $kv['Keyups today'] ?? '0';
        $keyups = (int)filter_var($keyupsRaw, FILTER_SANITIZE_NUMBER_INT);

        return [
            'rx'             => $rx,
            'tx_time_today'  => $txSeconds,
            'tx_time_raw'    => trim($txRaw),
            'keyups_today'   => max(0, $keyups),
            'signal_raw'     => trim($signalRaw),
            'timestamp'      => time(),
        ];
    }

    /**
     * Convierte string de tiempo (mm:ss, hh:mm:ss, hh:mm:ss:ms o solo segundos) a int segundos.
     * Tolerante: si no puede parsear, retorna 0.
     */
    private static function parseTimeToSeconds(string $time): int
    {
        $time = trim($time);
        if ($time === '' || strtoupper($time) === 'N/A') {
            return 0;
        }

        // AllStarLink puede enviar hasta 4 partes (hh:mm:ss:ms)
        $parts = explode(':', $time);
        $parts = array_map('intval', $parts);

        return match (count($parts)) {
            4 => $parts[0] * 3600 + $parts[1] * 60 + $parts[2], // Ignorar ms
            3 => $parts[0] * 3600 + $parts[1] * 60 + $parts[2],
            2 => $parts[0] * 60 + $parts[1],
            1 => $parts[0],
            default => 0,
        };
    }

    /**
     * Ejecuta el wrapper con exec() y valida exit code.
     * @throws RuntimeException si exit code != 0
     */
    private function run(string $cmd, string $extraArg = ''): string
    {
        if (!in_array($cmd, self::ALLOWED, true)) {
            throw new RuntimeException("Comando no permitido: {$cmd}");
        }

        if ($extraArg !== '' && !ctype_digit($extraArg)) {
            throw new RuntimeException("Argumento inválido: {$extraArg}");
        }

        $isWindows = strtoupper(substr(PHP_OS_FAMILY, 0, 3)) === 'WIN';

        // En entornos Windows (desarrollo), Asterisk y chilemon-rpt no existen.
        // Devolvemos datos simulados para no romper el dashboard y evitar errores de "Ruta no encontrada".
        if ($isWindows) {
            if ($cmd === 'stats') {
                // Mock enriquecido con campos de actividad para desarrollo visual
                $mockRx     = rand(0, 1) ? 'YES' : 'NO';
                $mockKeyups = (string)rand(0, 50);
                $mockTx     = sprintf('%02d:%02d', rand(0, 5), rand(0, 59));

                return "System...........................................: ENABLED\n" .
                       "Nodes currently connected to us..................: 1000, 2000, 3001234\n" .
                       "Signal on input..................................: {$mockRx}\n" .
                       "Keyups today.....................................: {$mockKeyups}\n" .
                       "TX time today....................................: {$mockTx}\n";
            }
            if ($cmd === 'nodes') {
                return "T1000\nT2000\n*3333\nE3001234\nE3054614\n<NONE>\n";
            }
            // Para 'connect' y 'disconnect'
            return "Local simulate success";
        }

        $parts = ['sudo'];

        $parts[] = escapeshellarg($this->wrapper);
        $parts[] = escapeshellarg($cmd);
        $parts[] = escapeshellarg($this->nodeId);

        if ($extraArg !== '') {
            $parts[] = escapeshellarg($extraArg);
        }

        $fullCmd  = implode(' ', $parts) . ' 2>&1';
        $output   = [];
        $exitCode = -1;

        error_log("[AslRptService] Executing: {$fullCmd}");
        exec($fullCmd, $output, $exitCode);

        $outputStr = implode("\n", $output);

        if ($exitCode !== 0) {
            error_log("[AslRptService] Failed (exit={$exitCode}): {$outputStr}");
            throw new RuntimeException("Wrapper falló (exit={$exitCode}): {$outputStr}");
        }

        return $outputStr;
    }
}