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

        self::assertTrue(AslRptService::isLinked('3009999', $stats, 'T3009999, T1000'));
        self::assertFalse(AslRptService::isLinked('3009999', $stats, 'T1000, C3009999'));
        self::assertTrue(AslRptService::isLinked('3009999', $stats, 'T3009999, C30099991'));
        self::assertFalse(AslRptService::isLinked('1000', $stats, 'T1000'));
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
