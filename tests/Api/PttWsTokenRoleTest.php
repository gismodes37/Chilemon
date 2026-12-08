<?php
declare(strict_types=1);

namespace Tests\Api;

use PHPUnit\Framework\Attributes\Test;
use PHPUnit\Framework\TestCase;

/**
 * The WebSocket token must carry the caller's role, signed.
 *
 * The dashboard only lets admins connect/disconnect nodes
 * (connect.php -> Auth::requireAdmin()). The phone links nodes over /ws with the
 * token from ptt-ws-token.php, which is issued to any logged-in user because the
 * browser PTT needs it. So the role must travel inside the HMAC: admins sign
 * "admin|<username>", regular users sign the bare username, and the bridge
 * refuses link changes for anything it cannot verify as admin.
 */
final class PttWsTokenRoleTest extends TestCase
{
    private function source(string $relativePath): string
    {
        return (string) file_get_contents(dirname(__DIR__, 2) . '/' . $relativePath);
    }

    #[Test]
    public function adminRoleIsSignedNotPassedAsAParameter(): void
    {
        $source = $this->source('public/api/ptt-ws-token.php');

        self::assertStringContainsString('Auth::isAdmin()', $source);
        self::assertStringContainsString("'admin|' . \$username", $source);
        // The signature must be computed over the role-bearing subject.
        self::assertStringContainsString("hash_hmac('sha256', \$signedSubject, WEBRTC_SECRET", $source);
        // Never sign the bare username when the subject variable exists.
        self::assertStringNotContainsString("hash_hmac('sha256', \$username, WEBRTC_SECRET", $source);
    }

    #[Test]
    public function endpointStillRequiresASession(): void
    {
        $source = $this->source('public/api/ptt-ws-token.php');

        self::assertStringContainsString('Auth::isLoggedIn()', $source);
    }

    #[Test]
    public function bridgeValidatesTokensThroughTheSharedIdentityHelper(): void
    {
        $server = $this->source('app/Services/WebRTCBridge/server.py');

        self::assertStringContainsString('from app.Services.WebRTCBridge.authz import token_identity', $server);
        self::assertStringContainsString('def ws_token_identity', $server);
        self::assertStringContainsString('self._ws_identities[ws] = identity', $server);
    }

    #[Test]
    public function bridgeRefusesLinkChangesForNonAdmins(): void
    {
        $server = $this->source('app/Services/WebRTCBridge/server.py');

        self::assertStringContainsString(
            'if action in ("connect", "disconnect") and not is_admin:',
            $server
        );
        self::assertStringContainsString('requires an admin dashboard user', $server);
    }
}
