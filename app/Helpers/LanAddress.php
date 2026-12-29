<?php
declare(strict_types=1);

namespace App\Helpers;

/**
 * Picks the LAN address a phone should keep.
 *
 * SERVER_ADDR is only the address this browser happened to use. On a node with
 * cable and Wi-Fi that can be the DHCP one, and the paired phone is left with a
 * dead address as soon as the router hands out another. Prefer a fixed address,
 * then a wired one, but only inside the network the browser already reached:
 * another interface may belong to a network the phone cannot see.
 */
final class LanAddress
{
    private const VIRTUAL = '/^(lo|docker|br-|veth|virbr|tun|tap|wg|zt|tailscale|ppp)/';

    /** @return array{ip: string, fixed: ?bool} fixed is null when unknown */
    public static function forPairing(string $current): array
    {
        return self::choose(self::readInterfaces(), $current);
    }

    /**
     * @param string $json Output of `ip -j -4 addr show`
     * @return array{ip: string, fixed: ?bool}
     */
    public static function choose(string $json, string $current): array
    {
        $currentIsUsable = filter_var($current, FILTER_VALIDATE_IP) !== false
            && $current !== '::1'
            && !str_starts_with($current, '127.');

        $addresses = self::parse($json);
        $own = null;
        foreach ($addresses as $address) {
            if ($address['ip'] === $current) {
                $own = $address;
                break;
            }
        }

        if ($own !== null) {
            $candidates = array_filter(
                $addresses,
                static fn (array $a): bool => self::sameNetwork($a['ip'], $own['ip'], $own['prefix'])
                    && $a['prefix'] === $own['prefix']
            );
        } elseif ($currentIsUsable) {
            // Unknown topology (IPv6, NAT, no `ip`): keep what already works.
            return ['ip' => $current, 'fixed' => null];
        } else {
            $candidates = array_filter($addresses, static fn (array $a): bool => !$a['virtual']);
        }

        if ($candidates === []) {
            return ['ip' => $currentIsUsable ? $current : '', 'fixed' => null];
        }

        $best = null;
        $bestScore = -1;
        foreach ($candidates as $address) {
            $score = ($address['fixed'] ? 4 : 0)
                + ($address['wired'] ? 2 : 0)
                + ($address['ip'] === $current ? 1 : 0);
            if ($score > $bestScore) {
                $best = $address;
                $bestScore = $score;
            }
        }

        return ['ip' => $best['ip'], 'fixed' => $best['fixed']];
    }

    private static function readInterfaces(): string
    {
        if (!function_exists('shell_exec')) {
            return '';
        }

        return (string) shell_exec('PATH=/usr/sbin:/usr/bin:/sbin:/bin ip -j -4 addr show 2>/dev/null');
    }

    /** @return list<array{ip: string, prefix: int, fixed: bool, wired: bool, virtual: bool}> */
    private static function parse(string $json): array
    {
        $interfaces = json_decode($json, true);
        if (!is_array($interfaces)) {
            return [];
        }

        $found = [];
        foreach ($interfaces as $interface) {
            $name = is_array($interface) ? (string) ($interface['ifname'] ?? '') : '';
            // Without LOWER_UP the cable is unplugged or the Wi-Fi is not joined.
            if ($name === '' || $name === 'lo' || !in_array('LOWER_UP', (array) ($interface['flags'] ?? []), true)) {
                continue;
            }

            foreach ((array) ($interface['addr_info'] ?? []) as $info) {
                $ip = (string) ($info['local'] ?? '');
                $prefix = (int) ($info['prefixlen'] ?? 0);
                if (($info['scope'] ?? '') !== 'global' || $prefix < 1 || $prefix > 32
                    || filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4) === false) {
                    continue;
                }

                $virtual = preg_match(self::VIRTUAL, $name) === 1;
                $found[] = [
                    'ip'      => $ip,
                    'prefix'  => $prefix,
                    'fixed'   => empty($info['dynamic']),
                    'wired'   => !$virtual && !str_starts_with($name, 'wl'),
                    'virtual' => $virtual,
                ];
            }
        }

        return $found;
    }

    private static function sameNetwork(string $a, string $b, int $prefix): bool
    {
        $mask = -1 << (32 - $prefix);

        return (ip2long($a) & $mask) === (ip2long($b) & $mask);
    }
}
