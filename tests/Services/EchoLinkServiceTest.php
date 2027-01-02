<?php
declare(strict_types=1);

namespace Tests\Services;

use App\Services\EchoLinkException;
use App\Services\EchoLinkService;
use PHPUnit\Framework\Attributes\CoversClass;
use PHPUnit\Framework\Attributes\Test;
use PHPUnit\Framework\TestCase;

#[CoversClass(EchoLinkService::class)]
final class EchoLinkServiceTest extends TestCase
{
    /** @var list<array{list<string>, string}> */
    private array $calls = [];

    private function service(int $exit, string $stdout, string $stderr = ''): EchoLinkService
    {
        return new EchoLinkService('61916', function (array $arguments, string $stdin) use ($exit, $stdout, $stderr): array {
            $this->calls[] = [$arguments, $stdin];
            return [$exit, $stdout, $stderr];
        });
    }

    #[Test]
    public function the_password_travels_only_on_stdin(): void
    {
        $result = $this->service(0, "loaded=1\nrestart_needed=0\n")->save([
            'call' => 'CA2ABC-L', 'pwd' => 'a=b', 'node' => '123456',
            'name' => 'Juan', 'qth' => 'La Serena', 'email' => 'a@b.cl', 'extra' => 'x',
        ]);

        self::assertSame(['loaded' => true, 'restart_needed' => false], $result);
        self::assertSame([[
            ['echolink-save', '61916'],
            "call=CA2ABC-L\npwd=a=b\nnode=123456\nname=Juan\nqth=La Serena\nemail=a@b.cl\n",
        ]], $this->calls);
    }

    #[Test]
    public function a_line_break_cannot_smuggle_another_field(): void
    {
        try {
            $this->service(0, '')->save(['call' => "CA2ABC-L\npwd=x"]);
            self::fail('Expected a rejection');
        } catch (EchoLinkException) {
            self::assertSame([], $this->calls);
        }
    }

    #[Test]
    public function status_hides_the_sample_values_until_there_is_an_account(): void
    {
        $fields = "call=%s\nnode=1\nname=N\nqth=Q\nemail=E\n";
        $empty = $this->service(0, sprintf($fields, 'INVALID') . "has_password=0\nloaded=0\n")->status();
        self::assertSame('', $empty['call']);
        self::assertFalse($empty['loaded']);

        $ready = $this->service(0, sprintf($fields, 'CA2ABC-L') . "has_password=1\nenabled=1\nloaded=1\n")->status();
        self::assertSame(
            ['call' => 'CA2ABC-L', 'node' => '1', 'name' => 'N', 'qth' => 'Q', 'email' => 'E', 'has_password' => true, 'enabled' => true, 'loaded' => true],
            $ready
        );
    }

    #[Test]
    public function failures_say_what_to_do_without_leaking_details(): void
    {
        foreach ([
            ["Comando invalido: echolink-status\n", 'sudo install -m 755'],
            ["ERROR:clave inválida\n", 'clave inválida'],
        ] as [$stderr, $expected]) {
            try {
                $this->service(1, '', $stderr)->disable();
                self::fail('Expected a failure');
            } catch (EchoLinkException $e) {
                self::assertStringContainsString($expected, $e->getMessage());
            }
        }

        $this->expectException(\RuntimeException::class);
        $this->service(1, '', 'sudo: a password is required')->status();
    }

    #[Test]
    public function recognizes_dialed_echolink_nodes(): void
    {
        self::assertTrue(EchoLinkService::isEchoLinkNode('3009999'));
        foreach (['9999', '300999', '30099999', '4009999', "3009999\n"] as $node) {
            self::assertFalse(EchoLinkService::isEchoLinkNode($node));
        }
    }
}
