<?php
declare(strict_types=1);

namespace Tests\Helpers;

use App\Helpers\LanAddress;
use PHPUnit\Framework\Attributes\Test;
use PHPUnit\Framework\TestCase;

/** The pairing QR must carry an address that still works tomorrow. */
final class LanAddressTest extends TestCase
{
    /** @param list<array{0: string, 1: string, 2: bool, 3?: bool}> $rows name, ip, dynamic, link */
    private function interfaces(array $rows): string
    {
        return (string) json_encode(array_map(static function (array $row): array {
            $info = ['family' => 'inet', 'local' => $row[1], 'prefixlen' => 24, 'scope' => 'global'];
            if ($row[2]) {
                $info['dynamic'] = true;
            }
            return [
                'ifname' => $row[0],
                'flags' => ($row[3] ?? true) ? ['UP', 'LOWER_UP'] : ['NO-CARRIER', 'UP'],
                'addr_info' => [$info],
            ];
        }, $rows));
    }

    #[Test]
    public function fixedCableWinsWhenThePanelWasOpenedOverWifi(): void
    {
        $json = $this->interfaces([['eth0', '192.168.0.125', false], ['wlan0', '192.168.0.101', true]]);

        self::assertSame(['ip' => '192.168.0.125', 'fixed' => true], LanAddress::choose($json, '192.168.0.101'));
        self::assertSame(['ip' => '192.168.0.125', 'fixed' => true], LanAddress::choose($json, '192.168.0.125'));
    }

    #[Test]
    public function fixedWifiWinsOverDhcpCable(): void
    {
        $json = $this->interfaces([['eth0', '192.168.0.50', true], ['wlan0', '192.168.0.60', false]]);

        self::assertSame(['ip' => '192.168.0.60', 'fixed' => true], LanAddress::choose($json, '192.168.0.50'));
    }

    #[Test]
    public function aSingleDhcpAddressIsReportedAsNotFixed(): void
    {
        $json = $this->interfaces([['wlan0', '192.168.0.101', true]]);

        self::assertSame(['ip' => '192.168.0.101', 'fixed' => false], LanAddress::choose($json, '192.168.0.101'));
    }

    #[Test]
    public function anAddressInAnotherNetworkIsNeverOffered(): void
    {
        $json = $this->interfaces([['eth0', '10.0.0.5', false], ['wlan0', '192.168.0.101', true]]);

        self::assertSame('192.168.0.101', LanAddress::choose($json, '192.168.0.101')['ip']);
    }

    #[Test]
    public function anUnpluggedCableIsNeverOffered(): void
    {
        $json = $this->interfaces([['eth0', '192.168.0.125', false, false], ['wlan0', '192.168.0.101', true]]);

        self::assertSame('192.168.0.101', LanAddress::choose($json, '192.168.0.101')['ip']);
    }

    #[Test]
    public function theVpnAddressIsKeptWhenThePanelWasOpenedThroughIt(): void
    {
        $json = $this->interfaces([['eth0', '192.168.0.125', false], ['ztabc', '10.147.17.4', false]]);

        self::assertSame('10.147.17.4', LanAddress::choose($json, '10.147.17.4')['ip']);
    }

    #[Test]
    public function loopbackFallsBackToARealInterface(): void
    {
        $json = $this->interfaces([['docker0', '172.17.0.1', false], ['eth0', '192.168.0.125', true]]);

        self::assertSame('192.168.0.125', LanAddress::choose($json, '127.0.0.1')['ip']);
    }

    #[Test]
    public function withoutInterfaceDataTheCurrentAddressIsKept(): void
    {
        self::assertSame(['ip' => '192.168.0.101', 'fixed' => null], LanAddress::choose('', '192.168.0.101'));
        self::assertSame(['ip' => 'fe80::1', 'fixed' => null], LanAddress::choose('[]', 'fe80::1'));
        self::assertSame(['ip' => '', 'fixed' => null], LanAddress::choose('basura', '127.0.0.1'));
    }
}
