<?php
declare(strict_types=1);

namespace Tests\Security;

use PHPUnit\Framework\Attributes\Test;
use PHPUnit\Framework\TestCase;

/**
 * El token CSRF es obligatorio: omitirlo no puede saltarse la validación.
 */
final class CsrfRequiredTest extends TestCase
{
    private const ROOT = __DIR__ . '/../..';

    #[Test]
    public function everyMutatingEndpointRejectsAMissingToken(): void
    {
        $endpoints = [
            'connect.php',
            'disconnect.php',
            'echolink.php',
            'system_action.php',
            'delete_node.php',
            'favorites/save.php',
            'favorites/delete.php',
            'favorites/import.php',
        ];

        foreach ($endpoints as $endpoint) {
            $source = (string) file_get_contents(self::ROOT . '/public/api/' . $endpoint);

            self::assertStringContainsString('if (!Auth::validateCsrf($token))', $source, $endpoint);
            self::assertStringNotContainsString("\$token !== '' &&", $source, $endpoint);
        }
    }

    #[Test]
    public function diagnosticPagesAreNotPublished(): void
    {
        self::assertFileDoesNotExist(self::ROOT . '/public/test-db.php');
    }
}
