<?php
declare(strict_types=1);

namespace App\Services;

/**
 * Reads and changes the node's EchoLink account through chilemon-rpt.
 *
 * The wrapper validates every value again as root. The password travels on
 * stdin only, and never comes back.
 */
final class EchoLinkService
{
    public const FIELDS = ['call', 'pwd', 'node', 'name', 'qth', 'email'];

    private const WRAPPER = '/usr/local/bin/chilemon-rpt';

    private const OUTDATED = 'Falta actualizar el comando de ChileMon en el nodo. Ejecuta por SSH: '
        . 'sudo install -m 755 -o root -g root /opt/chilemon/bin/chilemon-rpt ' . self::WRAPPER;

    /** @var \Closure(list<string>, string): array{int, string, string} */
    private readonly \Closure $runner;

    /**
     * @param null|\Closure(list<string>, string): array{int, string, string} $runner
     *        receives the wrapper arguments and stdin; returns exit code, stdout and stderr
     */
    public function __construct(private readonly string $localNode, ?\Closure $runner = null)
    {
        $this->runner = $runner ?? self::runWrapper(...);
    }

    /** EchoLink nodes are dialed as 3 plus six digits. */
    public static function isEchoLinkNode(string $node): bool
    {
        return preg_match('/^3\d{6}$/D', $node) === 1;
    }

    /**
     * @return array{call: string, node: string, name: string, qth: string, email: string, has_password: bool, enabled: bool, loaded: bool}
     */
    public function status(): array
    {
        $values = $this->call(['echolink-status']);
        $configured = ($values['has_password'] ?? '0') === '1';

        $status = [];
        foreach (['call', 'node', 'name', 'qth', 'email'] as $field) {
            // Without an account the file only holds the sample values.
            $status[$field] = $configured ? ($values[$field] ?? '') : '';
        }

        return $status + [
            'has_password' => $configured,
            'enabled' => ($values['enabled'] ?? '0') === '1',
            'loaded' => ($values['loaded'] ?? '0') === '1',
        ];
    }

    /**
     * @param array<string, string> $account see FIELDS; an empty pwd keeps the stored one
     * @return array{loaded: bool, restart_needed: bool}
     */
    public function save(array $account): array
    {
        $stdin = '';
        foreach (self::FIELDS as $field) {
            $value = $account[$field] ?? '';
            if (preg_match('/[\x00-\x1F\x7F]/', $value) === 1) {
                throw new EchoLinkException('Los datos contienen caracteres no permitidos.');
            }
            $stdin .= "{$field}={$value}\n";
        }

        return self::outcome($this->call(['echolink-save', $this->localNode], $stdin));
    }

    /** @return array{loaded: bool, restart_needed: bool} */
    public function disable(): array
    {
        return self::outcome($this->call(['echolink-disable']));
    }

    /**
     * @param array<string, string> $values
     * @return array{loaded: bool, restart_needed: bool}
     */
    private static function outcome(array $values): array
    {
        return [
            'loaded' => ($values['loaded'] ?? '0') === '1',
            'restart_needed' => ($values['restart_needed'] ?? '1') === '1',
        ];
    }

    /**
     * @param list<string> $arguments
     * @return array<string, string>
     */
    private function call(array $arguments, string $stdin = ''): array
    {
        [$exitCode, $stdout, $stderr] = ($this->runner)($arguments, $stdin);

        if ($exitCode !== 0) {
            if (str_contains($stderr, 'Comando invalido')) {
                throw new EchoLinkException(self::OUTDATED);
            }
            if (preg_match('/^ERROR:(.+)$/m', $stderr, $match) === 1) {
                throw new EchoLinkException('El nodo rechazó el cambio: ' . trim($match[1]) . '.');
            }
            throw new \RuntimeException("chilemon-rpt {$arguments[0]} failed (exit={$exitCode}): {$stderr}");
        }

        $values = [];
        foreach (explode("\n", $stdout) as $line) {
            if (str_contains($line, '=')) {
                [$key, $value] = explode('=', $line, 2);
                $values[$key] = trim($value);
            }
        }

        return $values;
    }

    /**
     * @param list<string> $arguments
     * @return array{int, string, string}
     */
    private static function runWrapper(array $arguments, string $stdin): array
    {
        // Development machines have neither sudo nor Asterisk. Report the module
        // as loaded so that connecting to the mocked EchoLink nodes works.
        if (PHP_OS_FAMILY === 'Windows') {
            return [0, "has_password=0\nenabled=1\nloaded=1\nrestart_needed=0\n", ''];
        }

        $process = proc_open(
            ['sudo', '-n', self::WRAPPER, ...$arguments],
            [['pipe', 'r'], ['pipe', 'w'], ['pipe', 'w']],
            $pipes
        );
        if (!is_resource($process)) {
            throw new \RuntimeException('Could not start chilemon-rpt.');
        }

        fwrite($pipes[0], $stdin);
        fclose($pipes[0]);
        $stdout = (string) stream_get_contents($pipes[1]);
        $stderr = (string) stream_get_contents($pipes[2]);
        fclose($pipes[1]);
        fclose($pipes[2]);

        return [proc_close($process), $stdout, $stderr];
    }
}
