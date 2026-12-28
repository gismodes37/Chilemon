<?php
declare(strict_types=1);

/**
 * Tarjeta "Clima de la estación" (ancho completo, al final del dashboard).
 *
 * Solo imprime la estructura: weather.js pide los datos después de cargar la
 * página, así una fuente externa lenta nunca retrasa el dashboard.
 */

$weatherIsAdmin = \App\Auth\Auth::isAdmin();
$weatherAssets = dirname(__DIR__, 2) . '/assets';
$weatherBase = rtrim(BASE_URL, '/') . '/assets';
?>
<link rel="stylesheet" href="<?= $weatherBase ?>/css/weather.css?v=<?= (int)@filemtime($weatherAssets . '/css/weather.css') ?>">

<div class="row mt-4">
    <div class="col-12">
        <section class="card system-card" id="weather-card" aria-labelledby="weather-title">
            <div class="card-header d-flex flex-wrap justify-content-between align-items-center gap-2">
                <h6 class="mb-0" id="weather-title">
                    <i class="bi bi-cloud-sun" aria-hidden="true"></i> Estación Meteorológica
                </h6>
                <div class="d-flex align-items-center gap-2 small">
                    <span id="weather-meta"></span>
                    <?php if ($weatherIsAdmin): ?>
                        <button type="button" class="btn btn-sm btn-light" data-bs-toggle="modal"
                                data-bs-target="#weatherLocationModal" title="Configurar ubicación"
                                aria-label="Configurar ubicación">
                            <i class="bi bi-geo-alt" aria-hidden="true"></i>
                        </button>
                    <?php endif; ?>
                </div>
            </div>
            <div class="card-body">
                <div id="weather-alerts" aria-live="polite"></div>
                <div id="weather-body" data-admin="<?= $weatherIsAdmin ? '1' : '0' ?>">
                    <p class="text-muted mb-0">Cargando clima…</p>
                </div>
                <p class="weather-credits text-muted">
                    Riesgo estimado, no es una alerta oficial. Fuentes:
                    <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo</a>
                    (<a href="https://creativecommons.org/licenses/by/4.0/deed.es" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>)
                    y <a href="https://www.spaceweather.gov/" target="_blank" rel="noopener noreferrer">NOAA SWPC</a>.
                </p>
            </div>
        </section>
    </div>
</div>

<?php if ($weatherIsAdmin): ?>
<div class="modal fade" id="weatherLocationModal" tabindex="-1" aria-labelledby="weather-location-title" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered modal-lg">
        <form class="modal-content" id="weather-location-form" autocomplete="off">
            <div class="modal-header">
                <h5 class="modal-title" id="weather-location-title">
                    <i class="bi bi-geo-alt" aria-hidden="true"></i> Ubicación de la estación
                </h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
            </div>
            <div class="modal-body">
                <label class="form-label" for="weather-search">Buscar ciudad o dirección</label>
                <div class="input-group mb-2">
                    <input type="text" class="form-control" id="weather-search" placeholder="Ej: La Serena, Chile" maxlength="120">
                    <button type="button" class="btn btn-primary" id="weather-search-btn">
                        <i class="bi bi-search" aria-hidden="true"></i> Buscar
                    </button>
                </div>
                <div id="weather-map" class="mb-3"></div>
                <div class="row g-2">
                    <div class="col-md-6">
                        <label class="form-label" for="weather-label">Nombre a mostrar</label>
                        <input type="text" class="form-control" id="weather-label" name="label" maxlength="60" placeholder="La Serena">
                    </div>
                    <div class="col-6 col-md-3">
                        <label class="form-label" for="weather-lat">Latitud</label>
                        <input type="text" class="form-control" id="weather-lat" name="lat" inputmode="text" required placeholder="-29.9045">
                    </div>
                    <div class="col-6 col-md-3">
                        <label class="form-label" for="weather-lng">Longitud</label>
                        <input type="text" class="form-control" id="weather-lng" name="lng" inputmode="text" required placeholder="-71.2489">
                    </div>
                </div>
                <p class="form-text mb-0">
                    Arrastra el marcador azul o haz clic en el mapa para ajustar el punto. La ubicación se guarda
                    en este nodo; a Open-Meteo solo se envía redondeada a cerca de 1 km.
                </p>
                <div id="weather-location-feedback" class="mt-2" role="status"></div>
            </div>
            <div class="modal-footer">
                <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancelar</button>
                <button type="submit" class="btn btn-primary" id="weather-save-btn">Guardar ubicación</button>
            </div>
        </form>
    </div>
</div>
<?php endif; ?>

<?php // defer: se ejecuta después de Bootstrap y Leaflet, que se cargan al final de la página. ?>
<script defer src="<?= $weatherBase ?>/js/weather.js?v=<?= (int)@filemtime($weatherAssets . '/js/weather.js') ?>"></script>
