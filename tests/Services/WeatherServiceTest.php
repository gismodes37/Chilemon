<?php
declare(strict_types=1);

namespace Tests\Services;

use App\Services\SourceCache;
use App\Services\WeatherService;
use App\Services\WeatherSummary;
use InvalidArgumentException;
use PDO;
use PHPUnit\Framework\Attributes\CoversClass;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\Test;
use PHPUnit\Framework\TestCase;

/**
 * Tests de WeatherService sin red: se inyectan el HTTP y el reloj.
 */
#[CoversClass(WeatherService::class)]
#[CoversClass(SourceCache::class)]
#[CoversClass(WeatherSummary::class)]
final class WeatherServiceTest extends TestCase
{
    /** 2026-12-24 15:00 UTC = 12:00 en Chile (UTC-3). */
    private const NOW = 1798124400;
    private const PLACE = ['lat' => -29.9, 'lng' => -71.25, 'label' => 'La Serena'];

    private PDO $db;
    private string $dir;
    private int $now = self::NOW;
    private int $calls = 0;
    /** @var array<string, ?string> Respuestas por id de fuente */
    private array $bodies = [];
    private string|false $errorLog;

    protected function setUp(): void
    {
        $this->db = new PDO('sqlite::memory:', null, null, [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
        $this->dir = sys_get_temp_dir() . '/chilemon_weather_' . bin2hex(random_bytes(4));
        mkdir($this->dir);
        $this->errorLog = ini_set('error_log', $this->dir . '/php.log');
        $this->bodies = [
            'weather' => self::forecast(),
            'kp'      => '[{"time_tag":"2026-12-24T09:00:00","Kp":1.33},{"time_tag":"2026-12-24T12:00:00","Kp":2.33}]',
            'sfi'     => '[{"flux":128,"time_tag":"2026-12-23T20:00:00"}]',
        ];
    }

    protected function tearDown(): void
    {
        ini_set('error_log', (string)$this->errorLog);
        array_map(unlink(...), glob($this->dir . '/*') ?: []);
        rmdir($this->dir);
    }

    // --- Datos normales ---------------------------------------------

    #[Test]
    public function reportsCalmWeatherWithoutAlertsOrSnow(): void
    {
        $w = $this->report()['weather'];

        $this->assertSame(19, $w['current']['temperature']);
        $this->assertSame('SO', $w['current']['wind_from']);
        $this->assertSame([], $w['alerts']);
        $this->assertNull($w['snow48']);
        $this->assertNull($w['frost48']);
        $this->assertCount(5, $w['days']);
        $this->assertSame('Hoy', $w['days'][0]['name']);
        $this->assertSame('vie', $w['days'][1]['name']);
        $this->assertFalse($w['stale']);
    }

    #[Test]
    public function withoutLocationOnlyPropagationIsRequested(): void
    {
        $report = $this->service()->getReport(null);

        $this->assertFalse($report['configured']);
        $this->assertNull($report['weather']);
        $this->assertSame(128, $report['propagation']['sfi']);
    }

    // --- Avisos -------------------------------------------------------

    /** @return array<string, array{float, ?string}> */
    public static function gusts(): array
    {
        return [
            'bajo el umbral' => [49.9, null],
            'precaución'     => [50.0, 'warning'],
            'casi peligro'   => [79.9, 'warning'],
            'peligro'        => [80.0, 'danger'],
        ];
    }

    #[Test]
    #[DataProvider('gusts')]
    public function gustThresholdsSetTheAlertLevel(float $gust, ?string $level): void
    {
        $this->bodies['weather'] = self::forecast(hours: ['2026-12-25T17:00' => ['wind_gusts_10m' => $gust]]);
        $alerts = $this->report()['weather']['alerts'];

        $this->assertSame($level, $alerts[0]['level'] ?? null);
        if ($level !== null) {
            $this->assertStringContainsString('mañana a las 17:00', $alerts[0]['text']);
        }
    }

    #[Test]
    public function pastHoursNeverRaiseAlerts(): void
    {
        // Ráfaga a las 09:00 locales; "ahora" son las 12:00.
        $this->bodies['weather'] = self::forecast(hours: ['2026-12-24T09:00' => ['wind_gusts_10m' => 120]]);
        $this->assertSame([], $this->report()['weather']['alerts']);
    }

    #[Test]
    public function cachedForecastDropsAlertOnceItsHourHasPassed(): void
    {
        $this->bodies['weather'] = self::forecast(hours: ['2026-12-24T12:00' => ['wind_gusts_10m' => 90]]);
        $this->assertCount(1, $this->report()['weather']['alerts']);

        $this->bodies = [];      // Sin internet
        $this->now += 2 * 3600;  // 14:00 locales
        $this->assertSame([], $this->report()['weather']['alerts']);
    }

    #[Test]
    public function thunderstormOutranksWind(): void
    {
        $this->bodies['weather'] = self::forecast(hours: [
            '2026-12-24T18:00' => ['weather_code' => 95],
            '2026-12-24T15:00' => ['wind_gusts_10m' => 60],
        ]);
        $w = $this->report()['weather'];

        $this->assertSame('danger', $w['storm']['level']);
        $this->assertStringContainsString('hoy a las 18:00', $w['alerts'][0]['text']);
        $this->assertSame('warning', $w['alerts'][1]['level']);
    }

    #[Test]
    public function highCapeNeedsRainProbabilityToWarn(): void
    {
        $this->bodies['weather'] = self::forecast(hours: ['2026-12-24T18:00' => ['cape' => 1500]]);
        $this->assertSame('none', $this->report()['weather']['storm']['level']);

        $this->bodies['weather'] = self::forecast(
            hours: ['2026-12-24T18:00' => ['cape' => 1500, 'precipitation_probability' => 60]]
        );
        $this->now += 1800;
        $this->assertSame('warning', $this->report()['weather']['storm']['level']);
    }

    #[Test]
    public function coldZonesShowSnowFrostAndIce(): void
    {
        $this->bodies['weather'] = self::forecast(hours: [
            '2026-12-24T20:00' => ['snowfall' => 2.1, 'temperature_2m' => -4],
            '2026-12-24T21:00' => ['snowfall' => 1.4, 'weather_code' => 66],
        ]);
        $w = $this->report()['weather'];

        $this->assertSame(3.5, $w['snow48']);
        $this->assertSame(-4, $w['frost48']);
        $texts = implode('|', array_column($w['alerts'], 'text'));
        $this->assertStringContainsString('hielo', $texts);
        $this->assertStringContainsString('3,5 cm', $texts);
    }

    // --- Caché y fallos ----------------------------------------------

    #[Test]
    public function secondReadComesFromCacheWithIdenticalData(): void
    {
        // Valores exactos (-4.0): JSON no debe convertirlos en enteros.
        $this->bodies['weather'] = self::forecast(hours: ['2026-12-24T20:00' => ['temperature_2m' => -4, 'snowfall' => 2]]);
        $first = $this->report();

        $this->assertSame($first, $this->report());
        $this->assertSame(-4, $first['weather']['frost48']);
        $this->assertSame(1, $this->calls);
    }

    #[Test]
    public function outageServesStaleDataAndWaitsBeforeRetrying(): void
    {
        $this->report();
        $good = $this->bodies;
        $this->bodies = [];
        $this->now += 2 * 3600;

        $report = $this->report();
        $this->assertTrue($report['weather']['stale']);
        $this->assertSame(7200, $report['weather']['age']);
        $this->assertSame(2, $this->calls);

        $this->report();
        $this->assertSame(2, $this->calls, 'No debe insistir durante la espera');

        $this->bodies = $good;
        $this->now += 301;
        $this->assertFalse($this->report()['weather']['stale']);
    }

    #[Test]
    public function dataOlderThanOneDayIsHidden(): void
    {
        $this->report();
        $this->bodies = [];
        $this->now += 90000;

        $report = $this->report();
        $this->assertNull($report['weather']);
        $this->assertNull($report['propagation']);
    }

    /** @return array<string, array{?string}> */
    public static function brokenBodies(): array
    {
        return [
            'sin respuesta'   => [null],
            'html'            => ['<html>502</html>'],
            'error de la API' => ['{"error":true,"reason":"x"}'],
            'sin pronóstico'  => ['{"current":{"temperature_2m":10}}'],
            'escalar'         => ['42'],
        ];
    }

    #[Test]
    #[DataProvider('brokenBodies')]
    public function brokenForecastDoesNotReplaceGoodCache(?string $body): void
    {
        $this->report();
        $this->bodies['weather'] = $body;
        $this->now += 1801;

        $w = $this->report()['weather'];
        $this->assertSame(19, $w['current']['temperature']);
        $this->assertTrue($w['stale']);
    }

    #[Test]
    public function fetcherExceptionIsContained(): void
    {
        $service = new WeatherService($this->db, $this->dir, fn() => throw new \RuntimeException('boom'), fn() => $this->now);
        $report = $service->getReport(self::PLACE);

        $this->assertTrue($report['ok']);
        $this->assertNull($report['weather']);
    }

    #[Test]
    public function changingLocationDoesNotReuseTheOldForecast(): void
    {
        $this->report();
        $this->bodies['weather'] = null;
        $report = $this->service()->getReport(['lat' => -53.16, 'lng' => -70.91, 'label' => 'Punta Arenas']);
        $this->assertNull($report['weather']);
    }

    // --- Propagación --------------------------------------------------

    /** @return array<string, array{?string, ?string, ?float, ?int}> */
    public static function noaaFormats(): array
    {
        return [
            'objetos 2026'        => ['[{"time_tag":"2026-12-24T12:00:00","Kp":2.33}]', '[{"flux":128}]', 2.3, 128],
            'filas anteriores'    => ['[["time_tag","Kp"],["2026-12-24 12:00:00.000","2.33"]]', '{"Flux":"128"}', 2.3, 128],
            'bytes nulos'         => ["[{\"time_tag\":\"2026-12-24T12:00:00\",\"Kp\":2.33}]\0\0", '[{"flux":128}]', 2.3, 128],
            'Kp de hace dos días' => ['[{"time_tag":"2026-12-22T12:00:00","Kp":7}]', '[{"flux":128}]', null, 128],
            'solo Kp'             => ['[{"time_tag":"2026-12-24T12:00:00","Kp":2.33}]', null, 2.3, null],
        ];
    }

    #[Test]
    #[DataProvider('noaaFormats')]
    public function readsBothNoaaFormats(?string $kp, ?string $sfi, ?float $expectedKp, ?int $expectedSfi): void
    {
        $this->bodies['kp'] = $kp;
        $this->bodies['sfi'] = $sfi;
        $p = $this->report()['propagation'];

        $this->assertSame($expectedKp, $p['kp']);
        $this->assertSame($expectedSfi, $p['sfi']);
    }

    #[Test]
    public function losingOneSourceKeepsTheOthersLastValue(): void
    {
        $this->report();
        $this->bodies['sfi'] = null;
        $this->now += 3601;
        $p = $this->report()['propagation'];

        $this->assertSame(128, $p['sfi']);
        $this->assertTrue($p['stale']);
    }

    #[Test]
    public function geomagneticStormUsesNoaaScale(): void
    {
        $this->bodies['kp'] = '[{"time_tag":"2026-12-24T12:00:00","Kp":6.67}]';
        $p = $this->report()['propagation'];

        $this->assertSame('Tormenta G2', $p['geomagnetic']);
        $this->assertSame('Perturbadas', $p['hf']);
    }

    // --- Ubicación ----------------------------------------------------

    #[Test]
    public function locationKeepsFineAdjustmentAndCanBeReplaced(): void
    {
        $service = $this->service();
        $this->assertNull($service->getLocation());

        $service->saveLocation('-29,90453', '-71.24894', "  La\nSerena ");
        $this->assertSame(['lat' => -29.9045, 'lng' => -71.2489, 'label' => 'La Serena'], $service->getLocation());

        $service->saveLocation('-53.16', '-70.91', 'Punta Arenas');
        $this->assertSame('Punta Arenas', $service->getLocation()['label']);
    }

    #[Test]
    public function savingANewLocationRemovesOldForecastFiles(): void
    {
        $this->report();
        $this->assertCount(1, glob($this->dir . '/cache_weather_*'));

        $this->service()->saveLocation('-53.16', '-70.91', 'Punta Arenas');
        $this->assertCount(0, glob($this->dir . '/cache_weather_*'));
        $this->assertCount(1, glob($this->dir . '/cache_kp*'));
    }

    #[Test]
    public function exactPositionIsNeverSentToTheWeatherProvider(): void
    {
        $sent = '';
        $service = new WeatherService($this->db, $this->dir, function (array $urls) use (&$sent): array {
            $sent = $urls['weather'];
            return [];
        }, fn(): int => $this->now);
        $service->getReport(['lat' => -29.9045, 'lng' => -71.2489, 'label' => '']);

        $this->assertStringContainsString('latitude=-29.90&longitude=-71.25&', $sent);
    }

    /** @return array<string, array{string, string}> */
    public static function badCoordinates(): array
    {
        return [
            'vacío'          => ['', ''],
            'texto'          => ['abc', '-71'],
            'latitud 91'     => ['91', '0'],
            'longitud -181'  => ['0', '-181'],
            'inyección'      => ['1&x=1', '0'],
            'desborde'       => ['1e999', '0'],
        ];
    }

    #[Test]
    #[DataProvider('badCoordinates')]
    public function rejectsInvalidCoordinates(string $lat, string $lng): void
    {
        $this->expectException(InvalidArgumentException::class);
        $this->service()->saveLocation($lat, $lng, '');
    }

    // --- Ayudas -------------------------------------------------------

    private function service(): WeatherService
    {
        return new WeatherService(
            $this->db,
            $this->dir,
            function (array $urls): array {
                $this->calls++;
                return array_intersect_key($this->bodies, $urls);
            },
            fn(): int => $this->now
        );
    }

    private function report(): array
    {
        return $this->service()->getReport(self::PLACE);
    }

    /** Pronóstico en calma de 7 días, con horas puntuales modificadas. */
    private static function forecast(array $hours = []): string
    {
        $base = [
            'temperature_2m' => 18, 'precipitation' => 0, 'precipitation_probability' => 5,
            'snowfall' => 0, 'weather_code' => 2, 'wind_gusts_10m' => 30, 'cape' => 0,
        ];
        $hourly = ['time' => []];
        $daily = ['time' => []];
        $start = gmmktime(0, 0, 0, 12, 24, 2026);

        for ($i = 0; $i < 7 * 24; $i++) {
            $time = gmdate('Y-m-d\TH:i', $start + $i * 3600);
            $hourly['time'][] = $time;
            foreach (array_merge($base, $hours[$time] ?? []) as $field => $value) {
                $hourly[$field][] = $value;
            }
        }
        for ($d = 0; $d < 7; $d++) {
            $daily['time'][] = gmdate('Y-m-d', $start + $d * 86400);
            foreach ([
                'weather_code' => 2, 'temperature_2m_max' => 21, 'temperature_2m_min' => 13, 'precipitation_sum' => 0,
                'precipitation_probability_max' => 5, 'snowfall_sum' => 0, 'wind_gusts_10m_max' => 36,
            ] as $field => $value) {
                $daily[$field][] = $value;
            }
        }

        return (string)json_encode([
            'utc_offset_seconds' => -10800,
            'current' => [
                'time' => '2026-12-24T12:00', 'interval' => 900, 'temperature_2m' => 19.2, 'apparent_temperature' => 18.4,
                'weather_code' => 2, 'wind_speed_10m' => 22, 'wind_gusts_10m' => 36, 'wind_direction_10m' => 225,
            ],
            'hourly' => $hourly,
            'daily'  => $daily,
        ]);
    }
}
