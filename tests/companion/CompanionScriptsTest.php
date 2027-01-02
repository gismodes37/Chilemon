<?php
declare(strict_types=1);

namespace Tests\Companion;

use App\Companion\CompanionScripts;
use PHPUnit\Framework\Attributes\CoversClass;
use PHPUnit\Framework\Attributes\Test;
use PHPUnit\Framework\TestCase;

#[CoversClass(CompanionScripts::class)]
final class CompanionScriptsTest extends TestCase
{
    private function scripts(): CompanionScripts
    {
        return new CompanionScripts(dirname(__DIR__, 2) . '/companion');
    }

    #[Test]
    public function serves_start_and_stop_with_crlf_line_endings(): void
    {
        foreach (['start-companion.bat' => 'companion.main', 'stop-companion.bat' => 'taskkill'] as $file => $marker) {
            $bat = $this->scripts()->read($file);

            self::assertNotNull($bat, $file);
            self::assertStringStartsWith('@echo off', $bat);
            self::assertStringContainsString($marker, $bat);
            self::assertStringNotContainsString("\n", str_replace("\r\n", '', $bat));
        }
    }

    #[Test]
    public function refuses_any_file_outside_the_allowlist(): void
    {
        foreach (['', 'config.toml', 'main.py', '../config/local.php', 'START-COMPANION.BAT', 'start-companion.bat/'] as $file) {
            self::assertNull($this->scripts()->read($file), $file);
        }
    }

    #[Test]
    public function dashboard_offers_both_scripts_behind_login_in_a_wide_modal(): void
    {
        $root = dirname(__DIR__, 2);
        $dashboard = (string) file_get_contents($root . '/public/views/dashboard.php');
        $endpoint = (string) file_get_contents($root . '/public/api/companion-script.php');

        self::assertMatchesRegularExpression(
            '/id="toolsModal"[^>]*>\s*<div class="[^"]*\bmodal-lg\b/',
            $dashboard
        );
        foreach (CompanionScripts::FILES as $file) {
            self::assertStringContainsString('api/companion-script.php?file=' . $file, $dashboard);
        }
        self::assertLessThan(
            strpos($endpoint, '->read('),
            strpos($endpoint, 'Auth::isLoggedIn()')
        );
    }
}
