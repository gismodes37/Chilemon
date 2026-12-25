<?php
declare(strict_types=1);

namespace App\Services;

/**
 * Interpreta los datos del clima: textos, iconos y avisos para la antena.
 *
 * Funciones puras: no consultan la red, la base de datos ni el reloj.
 * Los avisos son una ESTIMACIÓN propia, no una alerta meteorológica oficial.
 */
final class WeatherSummary
{
    /** Umbrales de ráfaga en km/h. Ajustar según la torre y la antena. */
    public const GUST_WARNING = 50;
    public const GUST_DANGER = 80;

    /** CAPE (J/kg) y probabilidad (%) que sugieren tormenta posible. */
    private const CAPE_WARNING = 1000;
    private const CAPE_MIN_PROBABILITY = 40;

    /** Nieve acumulada (cm en 48 h) desde la que se emite un aviso. */
    private const SNOW_WARNING_CM = 1.0;

    public const FORECAST_DAYS_SHOWN = 5;

    // ---------------------------------------------------------------
    //  Interpretación
    // ---------------------------------------------------------------

    /** Construye lo que se muestra, siempre respecto de la hora actual. */
    public static function build(array $data, int $now): array
    {
        // Open-Meteo entrega horas locales de la estación (timezone=auto).
        $localNow = $now + $data['utc_offset'];
        $hour = gmdate('Y-m-d\TH:00', $localNow);
        $today = gmdate('Y-m-d', $localNow);

        $upcoming = array_values(array_filter($data['hourly'], static fn(array $h): bool => $h['time'] >= $hour));
        $next24 = array_slice($upcoming, 0, 24);
        $next48 = array_slice($upcoming, 0, 48);

        $days = array_values(array_filter($data['daily'], static fn(array $d): bool => $d['time'] >= $today));
        $current = $data['current'];
        $code = (int)($current['weather_code'] ?? -1);

        $snow48 = round(array_sum(array_column($next48, 'snowfall')), 1);
        $temps = array_filter(array_column($next48, 'temperature_2m'), is_float(...));
        $min48 = $temps === [] ? null : min($temps);

        return [
            'current' => [
                'temperature' => self::round($current['temperature_2m'] ?? null),
                'feels_like'  => self::round($current['apparent_temperature'] ?? null),
                'text'        => self::describe($code),
                'wind'        => self::round($current['wind_speed_10m'] ?? null),
                'gust'        => self::round($current['wind_gusts_10m'] ?? null),
                'wind_from'   => self::compass($current['wind_direction_10m'] ?? null),
            ],
            'rain24' => [
                'mm'          => round(array_sum(array_column($next24, 'precipitation')), 1),
                'probability' => self::round(self::maxOf($next24, 'precipitation_probability')),
            ],
            'storm'  => self::stormRisk($next24),
            // Solo viajan cuando corresponde a la zona: en la costa no ocupan espacio.
            'snow48'  => $snow48 > 0 ? $snow48 : null,
            'frost48' => $min48 !== null && $min48 <= 0 ? self::round($min48) : null,
            'alerts'  => self::alerts($next24, $next48, $snow48, $today),
            'days'    => array_map(static fn(array $d): array => [
                'name'        => $d['time'] === $today ? 'Hoy' : self::dayName($d['time']),
                'icon'        => self::icon((int)($d['weather_code'] ?? -1)),
                'text'        => self::describe((int)($d['weather_code'] ?? -1)),
                'max'         => self::round($d['temperature_2m_max'] ?? null),
                'min'         => self::round($d['temperature_2m_min'] ?? null),
                'gust'        => self::round($d['wind_gusts_10m_max'] ?? null),
                'rain'        => round((float)($d['precipitation_sum'] ?? 0), 1),
                'probability' => self::round($d['precipitation_probability_max'] ?? null),
                'snow'        => round((float)($d['snowfall_sum'] ?? 0), 1),
            ], array_slice($days, 0, self::FORECAST_DAYS_SHOWN)),
        ];
    }

    /**
     * Avisos para la antena, del más grave al más leve.
     *
     * @return list<array{level: 'danger'|'warning', icon: string, text: string}>
     */
    private static function alerts(array $next24, array $next48, float $snow48, string $today): array
    {
        $alerts = [];

        $storm = self::stormRisk($next24);
        if ($storm['level'] !== 'none') {
            $alerts[] = [
                'level' => $storm['level'],
                'icon'  => 'bi-lightning-charge-fill',
                'text'  => $storm['level'] === 'danger'
                    ? 'Tormenta eléctrica prevista ' . self::when($storm['time'], $today) . ': desconecta las antenas con anticipación'
                    : 'Posible tormenta eléctrica ' . self::when($storm['time'], $today),
            ];
        }

        $peak = null;
        foreach ($next48 as $h) {
            if (($h['wind_gusts_10m'] ?? 0) > ($peak['wind_gusts_10m'] ?? 0)) {
                $peak = $h;
            }
        }
        if ($peak !== null && $peak['wind_gusts_10m'] >= self::GUST_WARNING) {
            $danger = $peak['wind_gusts_10m'] >= self::GUST_DANGER;
            $alerts[] = [
                'level' => $danger ? 'danger' : 'warning',
                'icon'  => 'bi-wind',
                'text'  => ($danger ? 'Peligro para la antena' : 'Precaución antena')
                    . sprintf(': ráfagas de %d km/h ', (int)round($peak['wind_gusts_10m']))
                    . self::when($peak['time'], $today),
            ];
        }

        foreach ($next48 as $h) {
            // 56/57: llovizna engelante. 66/67: lluvia engelante.
            if (in_array((int)($h['weather_code'] ?? -1), [56, 57, 66, 67], true)) {
                $alerts[] = [
                    'level' => 'warning',
                    'icon'  => 'bi-snow',
                    'text'  => 'Posible hielo en antena y cables ' . self::when($h['time'], $today),
                ];
                break;
            }
        }

        if ($snow48 >= self::SNOW_WARNING_CM) {
            $alerts[] = [
                'level' => 'warning',
                'icon'  => 'bi-snow2',
                'text'  => 'Nieve prevista: ' . self::decimal($snow48) . ' cm en 48 h; revisa la carga sobre la antena',
            ];
        }

        // usort es estable: dentro de un mismo nivel se conserva el orden.
        usort($alerts, static fn(array $a, array $b): int => ($a['level'] === 'danger' ? 0 : 1) <=> ($b['level'] === 'danger' ? 0 : 1));
        return $alerts;
    }

    /** @return array{level: 'none'|'warning'|'danger', time: ?string} */
    private static function stormRisk(array $hours): array
    {
        foreach ($hours as $h) {
            if (($h['weather_code'] ?? 0) >= 95) {
                return ['level' => 'danger', 'time' => $h['time']];
            }
        }
        foreach ($hours as $h) {
            if (
                ($h['cape'] ?? 0) >= self::CAPE_WARNING
                && ($h['precipitation_probability'] ?? 0) >= self::CAPE_MIN_PROBABILITY
            ) {
                return ['level' => 'warning', 'time' => $h['time']];
            }
        }
        return ['level' => 'none', 'time' => null];
    }

    public static function geomagneticLabel(float $kp): string
    {
        // Escala G de NOAA: Kp 5 = G1 ... Kp 9 = G5.
        return match (true) {
            $kp >= 5 => 'Tormenta G' . min(5, (int)floor($kp) - 4),
            $kp >= 4 => 'Activo',
            $kp >= 3 => 'Inestable',
            default  => 'Tranquilo',
        };
    }

    /** Orientación general para HF; no reemplaza un cálculo por banda. */
    public static function hfOutlook(?float $kp, ?float $sfi): ?string
    {
        if ($kp === null || $sfi === null) {
            return null;
        }
        return match (true) {
            $kp >= 5                => 'Perturbadas',
            $sfi >= 120 && $kp < 4  => 'Buenas',
            $sfi >= 90 && $kp < 4   => 'Regulares',
            default                 => 'Bajas',
        };
    }

    // ---------------------------------------------------------------
    //  Formato
    // ---------------------------------------------------------------

    private static function round(?float $value): ?int
    {
        return $value === null ? null : (int)round($value);
    }

    private static function decimal(float $value): string
    {
        return str_replace('.', ',', (string)$value);
    }

    private static function maxOf(array $rows, string $field): ?float
    {
        $values = array_filter(array_column($rows, $field), is_float(...));
        return $values === [] ? null : max($values);
    }

    private static function when(?string $time, string $today): string
    {
        if ($time === null) {
            return '';
        }
        $date = substr($time, 0, 10);
        $tomorrow = gmdate('Y-m-d', (int)strtotime($today . ' UTC') + 86400);
        $day = match ($date) {
            $today    => 'hoy',
            $tomorrow => 'mañana',
            default   => 'el ' . self::dayName($date),
        };
        return $day . ' a las ' . substr($time, 11, 5);
    }

    private static function dayName(string $date): string
    {
        $names = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'];
        return $names[(int)gmdate('w', (int)strtotime($date . ' UTC'))];
    }

    /** Dirección DESDE donde sopla el viento, con siglas en español. */
    private static function compass(?float $degrees): ?string
    {
        if ($degrees === null) {
            return null;
        }
        $points = ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO'];
        return $points[(int)round($degrees / 45) % 8];
    }

    /** Códigos meteorológicos WMO usados por Open-Meteo. */
    private static function describe(int $code): string
    {
        return match (true) {
            $code === 0                             => 'Despejado',
            $code === 1                             => 'Mayormente despejado',
            $code === 2                             => 'Parcialmente nublado',
            $code === 3                             => 'Nublado',
            in_array($code, [45, 48], true)         => 'Niebla',
            in_array($code, [51, 53, 55], true)     => 'Llovizna',
            in_array($code, [56, 57], true)         => 'Llovizna engelante',
            in_array($code, [61, 63], true)         => 'Lluvia',
            $code === 65                            => 'Lluvia intensa',
            in_array($code, [66, 67], true)         => 'Lluvia engelante',
            in_array($code, [71, 73, 77], true)     => 'Nieve',
            $code === 75                            => 'Nieve intensa',
            in_array($code, [80, 81, 82], true)     => 'Chubascos',
            in_array($code, [85, 86], true)         => 'Chubascos de nieve',
            $code >= 95                             => 'Tormenta eléctrica',
            default                                 => 'Sin información',
        };
    }

    /** Clase de Bootstrap Icons 1.10 para cada condición. */
    private static function icon(int $code): string
    {
        return match (true) {
            in_array($code, [0, 1], true)                       => 'bi-sun',
            $code === 2                                         => 'bi-cloud-sun',
            $code === 3                                         => 'bi-clouds',
            in_array($code, [45, 48], true)                     => 'bi-cloud-fog2',
            in_array($code, [51, 53, 55], true)                 => 'bi-cloud-drizzle',
            in_array($code, [56, 57, 66, 67], true)             => 'bi-cloud-sleet',
            in_array($code, [71, 73, 75, 77, 85, 86], true)     => 'bi-cloud-snow',
            in_array($code, [61, 63, 65, 80, 81, 82], true)     => 'bi-cloud-rain-heavy',
            $code >= 95                                         => 'bi-cloud-lightning-rain',
            default                                             => 'bi-question-circle',
        };
    }
}
