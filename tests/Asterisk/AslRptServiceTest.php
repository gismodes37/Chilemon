<?php
declare(strict_types=1);

namespace Tests\Asterisk;

use App\Services\AslRptService;
use PHPUnit\Framework\Attributes\CoversClass;
use PHPUnit\Framework\Attributes\Test;
use PHPUnit\Framework\TestCase;

#[CoversClass(AslRptService::class)]
final class AslRptServiceTest extends TestCase
{
    #[Test]
    public function directNodesIncludeContinuationLines(): void
    {
        $label = "Nodes currently connected to us..................: ";
        $raw = $label . "T1000, 2000, 3000, 4000\n                         : 3009999\nAutopatch....: ENABLED\n";

        self::assertSame(['1000', '2000', '3000', '4000', '3009999'], AslRptService::parseDirectNodesFromStats($raw));
        self::assertSame([], AslRptService::parseDirectNodesFromStats($label . "<NONE>\nAutopatch....: 5\n"));
        self::assertSame([], AslRptService::parseDirectNodesFromStats($label . "\nAutopatch....: 5\n"));
    }

    #[Test]
    public function aLinkStillConnectingIsNotLinked(): void
    {
        $stats = "Nodes currently connected to us..................: 3009999\n";

        self::assertSame('linked', AslRptService::linkState('3009999', $stats, 'T3009999, T1000'));
        self::assertSame('connecting', AslRptService::linkState('3009999', $stats, 'T1000, C3009999'));
        self::assertSame('linked', AslRptService::linkState('3009999', $stats, 'T3009999, C30099991'));
        self::assertSame('absent', AslRptService::linkState('1000', $stats, 'T1000'));
        // Another node's pending link is not ours.
        self::assertSame(['3009999'], AslRptService::parseConnectingNodes($stats, 'C3009999, C2000'));
    }

    #[Test]
    public function aSlowLinkIsWaitedForButAMissingOneIsNot(): void
    {
        $wait = static function (array $states): array {
            $polls = 0;
            $linked = AslRptService::awaitLink(static function () use ($states, &$polls): string {
                return $states[min($polls++, count($states) - 1)];
            }, 30, 300, 10);
            return [$linked, $polls];
        };

        // Linked at the eighth poll: past the 30 ms limit for absent nodes.
        self::assertSame([true, 8], $wait([...array_fill(0, 7, 'connecting'), 'linked']));

        [$linked, $polls] = $wait(['absent']);
        self::assertFalse($linked);
        self::assertLessThan(8, $polls);

        // It was being set up and the station hung up.
        [$linked, $polls] = $wait([...array_fill(0, 5, 'connecting'), 'absent']);
        self::assertFalse($linked);
        self::assertSame(6, $polls);

        self::assertFalse($wait(['connecting'])[0]);
    }

    #[Test]
    public function stats(): void
    {
        $this->markTestIncomplete('TODO: requires AslRptService mocking strategy');
    }

    #[Test]
    public function nodes(): void
    {
        $this->markTestIncomplete('TODO: requires AslRptService mocking strategy');
    }

    #[Test]
    public function connect(): void
    {
        $this->markTestIncomplete('TODO: requires AslRptService mocking strategy');
    }

    #[Test]
    public function disconnect(): void
    {
        $this->markTestIncomplete('TODO: requires AslRptService mocking strategy');
    }

    #[Test]
    public function constructorThrowsWithoutNodeId(): void
    {
        $this->markTestIncomplete('TODO: requires AslRptService mocking strategy');
    }
}
