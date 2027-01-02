<?php
declare(strict_types=1);

/**
 * ---------------------------------------------------------
 * dashboard.php
 * ---------------------------------------------------------
 * Vista principal del dashboard ChileMon.
 *
 * Responsabilidades:
 * - Renderizar nodos monitoreados
 * - Mostrar actividad reciente
 * - Mostrar información del sistema
 *
 * Importante:
 * - NO inicia sesión aquí; eso ya viene resuelto desde index.php
 * - NO debe romper si faltan campos opcionales en la tabla nodes
 * - Toma variables preparadas desde public/index.php
 */

require_once ROOT_PATH . '/app/Core/Database.php';
require_once ROOT_PATH . '/app/Core/NodeLogger.php';

use App\Core\NodeLogger;

/**
 * ---------------------------------------------------------
 * Actividad reciente
 * ---------------------------------------------------------
 */
$recentEvents = [];

try {
    $recentEvents = NodeLogger::latest(10);
    if (!is_array($recentEvents)) {
        $recentEvents = [];
    }
} catch (\Throwable $e) {
    $recentEvents = [];
}

/**
 * ---------------------------------------------------------
 * Valores defensivos
 * ---------------------------------------------------------
 */
$ipv4_list    = $ipv4_list ?? [];
$ipv6_list    = $ipv6_list ?? [];
$nodos        = $nodos ?? [];
$dbError      = $dbError ?? null;
$darkMode     = $darkMode ?? true;
$estadisticas = $estadisticas ?? [
    'total_nodos'    => 0,
    'nodos_online'   => 0,
    'nodos_idle'     => 0,
    'total_usuarios' => 0,
];
$systemInfo = $systemInfo ?? [
    'web_port'         => 80,
    'cpu_temp_c'       => 0,
    'cpu_temp_f'       => 32,
    'cpu_model'        => 'Desconocido',
    'cpu_board'        => '',
    'cpu_cores'        => 0,
    'mem_total'        => '—',
    'mem_used'         => '—',
    'mem_available'    => '—',
    'mem_used_percent' => 0,
    'uptime'           => '—',
    'kernel'           => '—',
    'hostname'         => 'desconocido',
    'php_version'      => PHP_VERSION,
    'timezone'         => date_default_timezone_get(),
];

?>

<?php require ROOT_PATH . '/public/views/partials/head.php'; ?>
<?php require ROOT_PATH . '/public/views/partials/header.php'; ?>

<main class="container mt-4">

    <?php if (!empty($dbError)): ?>
        <div class="alert alert-danger">
            <i class="bi bi-exclamation-triangle"></i>
            <?= htmlspecialchars((string)$dbError, ENT_QUOTES, 'UTF-8') ?>
        </div>
    <?php endif; ?>

    <?php
    /**
     * Registration banner state
     */
    $_regConfigFile = ROOT_PATH . '/config/local.php';
    $_regLocal = file_exists($_regConfigFile) ? (require $_regConfigFile) : [];
    $_hasRegToken = !empty($_regLocal['registration_token']);
    $_hubUrlConfigured = defined('HUB_URL') && HUB_URL !== '';

    // Check with hub if this node is already registered
    $_isRegistered = false;
    if ($_hasRegToken && $_hubUrlConfigured && defined('ASL_NODE') && ASL_NODE !== '') {
        $_checkUrl = rtrim(HUB_URL, '/') . '/api/map/check.php?node_id=' . urlencode((string)ASL_NODE);
        $_ctx = stream_context_create(['http' => ['timeout' => 2, 'method' => 'GET']]);
        $_resp = @file_get_contents($_checkUrl, false, $_ctx);
        if ($_resp !== false) {
            $_data = json_decode($_resp, true);
            if (is_array($_data) && !empty($_data['ok']) && !empty($_data['registered'])) {
                $_isRegistered = true;
            }
        }
    }

    // A hub outage must not show the banner or make the operator retry a token.
    $showRegBanner = $_hasRegToken && $_hubUrlConfigured && $_resp !== false && !$_isRegistered;
    ?>
    <?php if ($showRegBanner): ?>
    <div class="alert alert-info alert-dismissible fade show" id="reg-banner" role="alert">
        <i class="bi bi-geo-alt-fill"></i>
        <strong>¡Registrá tu instalación!</strong>
        Registrá tu nodo en el mapa comunitario de ChileMon para que otros operadores puedan verte.
        <button type="button" class="btn btn-primary btn-sm ms-3" data-bs-toggle="modal" data-bs-target="#regModal">
            <i class="bi bi-pencil-square"></i> Registrarse
        </button>
        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Cerrar"
            onclick="sessionStorage.setItem('chilemon_reg_banner_dismissed', '1')"></button>
    </div>
    <script>
    // Clear stale flags — server-side check is authoritative now
    localStorage.removeItem('chilemon_registered');
    sessionStorage.removeItem('chilemon_reg_banner_dismissed');
    </script>
    <?php endif; ?>

    <div class="acceso-rapido hover-lift">
        <div class="row align-items-center">
            <div class="col-12">
                <h5 class="mb-3"><i class="bi bi-grid-3x3-gap"></i> Accesos rápidos</h5>
                <div class="d-flex flex-wrap justify-content-center gap-2">

                <!-- AllStarLink Dropdown Inicio -->
                <div class="dropdown">
                    <button class="btn btn-outline-custom btn-sm py-1 px-3 dropdown-toggle"
                            type="button"
                            data-bs-toggle="dropdown"
                            aria-expanded="false">
                        <i class="bi bi-globe"></i> AllStarLink
                    </button>

                    <ul class="dropdown-menu">
                        <li>
                            <a class="dropdown-item"
                            href="https://www.allstarlink.org/"
                            target="_blank" rel="noopener noreferrer">
                                <i class="bi bi-globe"></i> AllStarLink !
                            </a>
                        </li>

                        <li>
                            <a class="dropdown-item"
                            href="https://stats.allstarlink.org/maps/allstarUSAMap.html"
                            target="_blank" rel="noopener noreferrer">
                                <i class="bi bi-globe"></i> AllStar Maps !
                            </a>
                        </li>

                        <li>
                            <a class="dropdown-item"
                            href="https://allstarlink.github.io/"
                            target="_blank" rel="noopener noreferrer">
                                <i class="bi bi-globe"></i> AllStar How To
                            </a>
                        </li>

                        <li>
                            <a class="dropdown-item"
                            href="https://wiki.allstarlink.org/archive/"
                            target="_blank" rel="noopener noreferrer">
                                <i class="bi bi-globe"></i> AllStar Wiki
                            </a>
                        </li>

                        <li>
                            <a class="dropdown-item"
                            href="https://repo.allstarlink.org/images/pi/"
                            target="_blank" rel="noopener noreferrer">
                                <i class="bi bi-globe"></i> AllStar Repository
                            </a>
                        </li>
                    </ul>
                </div>
                <!-- AllStarLink Dropdown Fin -->


                    <!-- ChileMon Dropdown Inicio -->
                    <div class="dropdown">
                        <button class="btn btn-outline-warning btn-sm py-1 px-3 dropdown-toggle"
                                type="button"
                                data-bs-toggle="dropdown"
                                aria-expanded="false">
                            <i class="bi bi-info-circle"></i> ChileMon
                        </button>

                        <ul class="dropdown-menu">
                            <li>
                                <a class="dropdown-item"
                                href="https://www.chilemon.app/"
                                target="_blank" rel="noopener noreferrer">
                                    <i class="bi bi-globe"></i> Web Site Chilemon
                                </a>
                            </li>

                            <li>
                                <a class="dropdown-item"
                                href="https://github.com/gismodes37/Chilemon"
                                target="_blank" rel="noopener noreferrer">
                                    <i class="bi bi-github"></i> Repositorio Chilemon
                                </a>
                            </li>

                            <li>
                                <a class="dropdown-item"
                                href="https://github.com/gismodes37/Chilemon/blob/main/README.md"
                                target="_blank" rel="noopener noreferrer">
                                    <i class="bi bi-book"></i> Manual / Usuario Chilemon
                                </a>
                            </li>

                            <li><hr class="dropdown-divider"></li>

                            <li>
                                <a class="dropdown-item"
                                href="https://github.com/gismodes37/Chilemon/blob/main/docs/soporte.md"
                                target="_blank" rel="noopener noreferrer">
                                    <i class="bi bi-globe"></i> Soporte
                                </a>
                            </li>

                            <li>
                                <a class="dropdown-item"
                                href="https://www.qsl.net/ca2iig/"
                                target="_blank" rel="noopener noreferrer">
                                    <i class="bi bi-globe"></i> Web Site Desarrollador
                                </a>
                            </li>
                        </ul>
                    </div>
                    <!-- ChileMon Dropdown Fin -->


                    <?php if (defined('HUB_URL') && HUB_URL !== ''): ?>
                        <?php
                        $mapUrl = HUB_MODE
                            ? rtrim(BASE_URL, '/') . '/map.php'
                            : rtrim(HUB_URL, '/') . '/map.php';
                        ?>
                        <button class="btn btn-outline-success btn-sm py-1 px-3"
                            type="button"
                            data-bs-toggle="modal"
                            data-bs-target="#regModal"
                            title="Registrar este nodo en el mapa comunitario">
                            <i class="bi bi-geo-alt"></i> 1.- Registrar en el mapa
                        </button>
                        <button class="btn btn-outline-success btn-sm py-1 px-3"
                            onclick="window.open('<?= htmlspecialchars($mapUrl, ENT_QUOTES, 'UTF-8') ?>', '<?= HUB_MODE ? '_self' : '_blank' ?>')">
                            <i class="bi bi-map"></i> 2.- ChileMon Map
                        </button>
                        
                    <?php endif; ?>

                    <div class="dropdown">
                        <button class="btn btn-outline-info btn-sm py-1 px-3 dropdown-toggle"
                            id="btn-companion-download"
                            type="button"
                            data-bs-toggle="dropdown"
                            aria-expanded="false"
                            title="Descargar el Companion (audio nativo)">
                            <i class="bi bi-headphones"></i> Companion App
                        </button>

                        <ul class="dropdown-menu">
                            <li>
                                <button class="dropdown-item" type="button" onclick="downloadCompanion()">
                                    <i class="bi bi-microsoft"></i> Windows (instalador .bat)
                                </button>
                            </li>
                            <li>
                                <button class="dropdown-item" type="button" onclick="downloadAndroidCompanion()">
                                    <i class="bi bi-android2"></i> Android (instalador .apk)
                                </button>
                            </li>
                            <li><hr class="dropdown-divider"></li>
                            <li>
                                <button class="dropdown-item" type="button"
                                    data-bs-toggle="modal" data-bs-target="#androidPairModal">
                                    <i class="bi bi-qr-code"></i> Android: vincular con QR
                                </button>
                            </li>
                        </ul>
                    </div>
                                        
                    <button class="btn btn-outline-info btn-sm py-1 px-3"
                        id="btn-audio-settings"
                        title="Configuración de audio">
                        <i class="bi bi-sliders"></i> Audio
                    </button>

                    <button class="btn btn-outline-warning btn-sm py-1 px-3"
                        id="btn-settings"
                        data-bs-toggle="modal"
                        data-bs-target="#toolsModal"
                        title="Herramientas disponibles para la PC">
                        <i class="bi bi-gear"></i> Settings
                    </button>

                    <!-- EchoLink Dropdown Inicio -->
                    <div class="dropdown">
                        <button class="btn btn-echolink btn-sm py-1 px-3 dropdown-toggle"
                            id="btn-echolink"
                            type="button"
                            data-bs-toggle="dropdown"
                            aria-expanded="false">
                            <i class="bi bi-broadcast-pin"></i> EchoLink
                        </button>

                        <ul class="dropdown-menu">
                            <?php if (\App\Auth\Auth::isAdmin()): ?>
                            <li>
                                <button class="dropdown-item" type="button"
                                    data-bs-toggle="modal" data-bs-target="#echolinkModal">
                                    <i class="bi bi-gear"></i> Configurar cuenta
                                </button>
                            </li>
                            <li><hr class="dropdown-divider"></li>
                            <?php endif; ?>
                            <li>
                                <a class="dropdown-item"
                                href="https://www.echolink.org/validation/node_lookup.jsp"
                                target="_blank" rel="noopener noreferrer">
                                    <i class="bi bi-search"></i> Node Number Lookup
                                </a>
                            </li>
                            <li>
                                <a class="dropdown-item"
                                href="https://echolink.org/logins.jsp"
                                target="_blank" rel="noopener noreferrer">
                                    <i class="bi bi-people"></i> Current Logins
                                </a>
                            </li>
                        </ul>
                    </div>
                    <!-- EchoLink Dropdown Fin -->

                </div>
            </div>
        </div>
    </div>


     <!-- =========================================
         Audio Spectrum Visualizer
         ========================================= -->
    <div class="card audio-visualizer-card mb-3">
        <div class="audio-visualizer-header">
            <span class="audio-visualizer-wordmark">CHILEMON <span class="audio-visualizer-dot">•</span> SPECTRUM</span>
            <span class="audio-visualizer-header-right">
                <span class="audio-visualizer-direction" id="audio-direction-chip" data-dir="tx">TX</span>
                <span class="audio-visualizer-state" id="audio-state-readout" data-state="silence">SIN SEÑAL</span>
                <span class="audio-visualizer-db" id="audio-db-readout">-- dB</span>
            </span>
        </div>
        <div class="audio-visualizer-screen">
            <canvas id="audio-canvas"
                class="audio-visualizer-canvas"
                title="Audio spectrum — RX/TX activity"></canvas>
        </div>
        <div class="audio-visualizer-footer">
            <span class="audio-visualizer-legend">
                <span class="audio-visualizer-legend-item rx"><i></i> RX</span>
                <span class="audio-visualizer-legend-item tx"><i></i> TX</span>
            </span>
            <span class="audio-visualizer-scale">
                <span>-60</span><span>-36</span><span>-12 dB</span>
            </span>
        </div>
    </div>


    <div class="control-panel hover-lift">
        <div class="row align-items-center">
            <div class="col-md-4">
                <h5 class="mb-2"><i class="bi bi-lightning-charge"></i> Conexión rápida</h5>
                <div class="input-group input-group-sm">
                    <span class="input-group-text"><i class="bi bi-hash"></i></span>
                    <input type="text" id="node-number" class="form-control form-control-sm node-input" placeholder="Ej: 12345" maxlength="10">
                    <button class="btn btn-outline-success btn-sm py-1 px-3" onclick="connectToNode()">
                        <i class="bi bi-telephone"></i> Conectar
                    </button>
                </div>
                <small class="text-muted">Número de nodo ASL. Para EchoLink: 3 y los 6 dígitos (9999 → 3009999)</small>
            </div>

            <div class="col-md-4">
                <div class="d-grid gap-2">
                    <button class="btn btn-outline-primary btn-sm py-1 px-3" id="btn-transmit"
                        onmousedown="window.pttWidget && window.pttWidget.keyPtt()"
                        onmouseup="window.pttWidget && window.pttWidget.unkeyPtt()"
                        onmouseleave="window.pttWidget && window.pttWidget.unkeyPtt()"
                        ontouchstart="window.pttWidget && window.pttWidget.keyPtt()"
                        ontouchend="window.pttWidget && window.pttWidget.unkeyPtt()">
                        <i class="bi bi-mic"></i> Transmitir
                    </button>
                    
                </div>
            </div>

            <div class="col-md-4 text-end">
                <div class="btn-group">
                    <button class="btn btn-sm btn-outline-info" onclick="refreshSystemInfo()">
                        <i class="bi bi-arrow-clockwise"></i> Refrescar
                    </button>
                </div>
                <div class="btn-group">    
                    <button class="btn btn-sm btn-outline-info" onclick="toggleTheme()"
                            data-theme-toggle data-theme-icon data-theme-title
                            aria-label="Cambiar modo de color"
                            title="<?= $darkMode ? 'Tema claro' : 'Tema oscuro' ?>">
                        <i class="bi <?= $darkMode ? 'bi-sun' : 'bi-moon-stars' ?>"></i>
                    </button>
                </div>
            </div>
        </div>
    </div>

    <div class="card shadow-sm hover-lift">
        <div class="card-header bg-dark text-white d-flex justify-content-between align-items-center flex-wrap gap-2">
            <h3 class="h5 mb-0">
                <i class="bi bi-diagram-3"></i> Nodos ASL Monitoreados
                <span class="badge bg-light text-dark ms-2" id="total-nodes-badge">
                    <?= (int)($estadisticas['total_nodos'] ?? count($nodos)) ?>
                </span>
            </h3>
            <div class="input-group" style="max-width: 250px;">
                <span class="input-group-text bg-white border-end-0"><i class="bi bi-search text-muted"></i></span>
                <input type="text" id="node-search-filter" class="form-control border-start-0 ps-0" placeholder=" Filtrar nodos...">
            </div>
        </div>

        <div class="card-body p-0">
            <div class="table-responsive">
                <table class="table table-hover supermon-table mb-0">
                    <thead>
                        <tr>
                            <th width="100">Nodo ID</th>
                            <th>Información del nodo</th>
                            <th>Descripción</th>
                            <th width="120">Recibido</th>
                            <th width="110">Actividad</th>
                            <th width="100">Enlace</th>
                            <th width="80">Dirección</th>
                            <th width="120">Conectado</th>
                            <th width="100">Modo</th>
                            <th width="150">Acciones</th>
                        </tr>
                    </thead>
                    <tbody id="nodes-table-body">
                        <?php if (empty($nodos)): ?>
                            <tr>
                                <td colspan="10" class="text-center py-4 text-muted">
                                    <i class="bi bi-exclamation-triangle"></i> No hay nodos disponibles
                                </td>
                            </tr>
                        <?php else: ?>
                            <?php foreach ($nodos as $nodo): ?>
                                <?php
                                $nodeId         = (string)($nodo['node'] ?? $nodo['node_id'] ?? '');
                                $nodeInfo       = (string)($nodo['info'] ?? $nodo['name'] ?? ('Nodo ' . $nodeId));
                                $isFav          = (bool)($nodo['is_favorite'] ?? false);
                                $receivedText   = (string)($nodo['received'] ?? '--');
                                $directionText  = (string)($nodo['direction'] ?? '');
                                $connectedText  = (string)($nodo['connected'] ?? '--');
                                $modeText       = (string)($nodo['mode'] ?? 'ASL');
                                $isOnline       = (bool)($nodo['online'] ?? false);
                                $visibilityType = (string)($nodo['visibility_type'] ?? '');
                                $remoteVisible  = $nodo['remote_visible'] ?? [];
                                $remoteCount    = (int)($nodo['remote_count'] ?? 0);
                                $canShowRemote  = (bool)($nodo['can_show_remote'] ?? false);
                                $remoteScope    = (string)($nodo['remote_scope'] ?? 'global');

                                if ($visibilityType === 'direct') {
                                    $badgeClass = 'bg-success';
                                    $linkLabel  = 'DIRECTO';
                                } elseif ($visibilityType === 'visible') {
                                    $badgeClass = 'bg-info';
                                    $linkLabel  = 'VISIBLE';
                                } else {
                                    $badgeClass = 'bg-secondary';
                                    $linkLabel  = 'DESCONOCIDO';
                                }

                                if ($receivedText === '') {
                                    $receivedText = '--';
                                }

                                if (!$isOnline && $visibilityType !== 'direct') {
                                    $directionText = '';
                                    $connectedText = '--';
                                }
                                ?>
                                <tr
                                id="node-row-<?= htmlspecialchars($nodeId, ENT_QUOTES, 'UTF-8') ?>"
                                class="<?= $visibilityType === 'direct' ? 'node-row-direct' : 'node-row-visible' ?>">
                                    <td>
                                        <?php if ($canShowRemote): ?>
                                            <button
                                                type="button"
                                                class="btn btn-link p-0 text-decoration-none fw-bold font-monospace"
                                                onclick='openRemoteNodesModal(
                                                    "<?= htmlspecialchars($nodeId, ENT_QUOTES, 'UTF-8') ?>",
                                                    <?= json_encode(array_values($remoteVisible), JSON_UNESCAPED_UNICODE | JSON_HEX_TAG | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_HEX_AMP) ?>,
                                                    <?= json_encode($remoteScope, JSON_UNESCAPED_UNICODE | JSON_HEX_TAG | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_HEX_AMP) ?>
                                                )'
                                                title="<?= $remoteScope === 'global' ? 'Ver topología global visible (mezcla varios enlaces)' : 'Ver nodos visibles en la red remota' ?>">

                                                <?= htmlspecialchars($nodeId, ENT_QUOTES, 'UTF-8') ?>
                                            </button>

                                            <?php if ($remoteCount > 0): ?>
                                             <small class="text-info ms-1">(<?= $remoteCount ?>)</small>
                                            <?php endif; ?>
                                        <?php else: ?>
                                            <span class="fw-bold font-monospace">
                                                <?= htmlspecialchars($nodeId, ENT_QUOTES, 'UTF-8') ?>
                                            </span>
                                        <?php endif; ?>
                                    </td>

                                    <td><?= htmlspecialchars($nodeInfo, ENT_QUOTES, 'UTF-8') ?></td>

                                    <td class="text-muted small"><?= htmlspecialchars((string)($nodo['description'] ?? ''), ENT_QUOTES, 'UTF-8') ?></td>

                                    <td><?= htmlspecialchars($receivedText, ENT_QUOTES, 'UTF-8') ?></td>

                                    <td>
                                        <span class="badge badge-activity-idle">
                                            <span class="activity-dot"></span> Idle
                                        </span>
                                    </td>

                                    <td>
                                        <span class="badge <?= $badgeClass ?>">
                                            <?= htmlspecialchars($linkLabel, ENT_QUOTES, 'UTF-8') ?>
                                        </span>
                                    </td>

                                    <td>
                                        <?php if ($directionText !== ''): ?>
                                            <span class="badge bg-info">
                                                <?= htmlspecialchars($directionText, ENT_QUOTES, 'UTF-8') ?>
                                            </span>
                                        <?php else: ?>
                                            <span class="text-muted">--</span>
                                        <?php endif; ?>
                                    </td>

                                    <td><?= htmlspecialchars($connectedText, ENT_QUOTES, 'UTF-8') ?></td>

                                    <td>
                                        <span class="badge <?= $modeText === 'EchoLink' ? 'bg-purple' : 'bg-secondary' ?>">
                                            <?= htmlspecialchars($modeText, ENT_QUOTES, 'UTF-8') ?>
                                        </span>
                                    </td>

                                    <td>
                                        <div class="btn-group btn-group-sm">
                                            <button class="btn btn-connect"
                                                onclick="connectToSpecificNode('<?= htmlspecialchars($nodeId, ENT_QUOTES, 'UTF-8') ?>')">
                                                <i class="bi bi-telephone"></i> Conectar
                                            </button>

                                            <button class="btn btn-outline-danger"
                                                onclick="disconnectFromNodeConfirm('<?= htmlspecialchars($nodeId, ENT_QUOTES, 'UTF-8') ?>')">
                                                <i class="bi bi-telephone-x"></i> Desconectar
                                            </button>

                                            <button class="btn btn-outline-warning"
                                                onclick="deleteNodeConfirm('<?= htmlspecialchars($nodeId, ENT_QUOTES, 'UTF-8') ?>')">
                                                <i class="bi bi-trash"></i> Eliminar
                                            </button>

                                            <button class="btn btn-monitor">
                                                <i class="bi bi-headphones"></i>
                                            </button>

                                            <button class="btn btn-outline-secondary">
                                                <i class="bi bi-info-circle"></i>
                                            </button>
                                        </div>
                                    </td>
                                </tr>
                            <?php endforeach; ?>
                        <?php endif; ?>
                    </tbody>
                </table>
            </div>
        </div>
    </div>

    <div class="card system-card shadow-sm mt-4">
        <div class="card-header d-flex justify-content-between align-items-center">
            <h6 class="mb-0"><i class="bi bi-activity"></i> Actividad reciente</h6>
            <span class="text-muted small">
                <?= !empty($recentEvents) ? 'Últimos ' . count($recentEvents) : 'Sin eventos' ?>
            </span>
        </div>

        <div class="card-body p-0">
            <div class="table-responsive">
                <table class="table table-hover supermon-table mb-0">
                    <thead>
                        <tr>
                            <th style="width: 180px;">Fecha</th>
                            <th style="width: 100px;">Nodo</th>
                            <th style="width: 140px;">Evento</th>
                            <th>Detalle</th>
                        </tr>
                    </thead>
                    <tbody>
                        <?php if (empty($recentEvents)): ?>
                            <tr>
                                <td colspan="4" class="text-center py-3 text-muted">
                                    <i class="bi bi-info-circle"></i> Aún no hay actividad registrada.
                                </td>
                            </tr>
                        <?php else: ?>
                            <?php foreach ($recentEvents as $ev): ?>
                                <?php
                                $createdAt = (string)($ev['created_at'] ?? '');
                                $nodeNum   = (string)($ev['node_number'] ?? '');
                                $type      = (string)($ev['event_type'] ?? '');
                                $details   = (string)($ev['details'] ?? '');

                                $badge = 'bg-secondary';
                                if ($type === 'connect') {
                                    $badge = 'bg-success';
                                } elseif ($type === 'disconnect') {
                                    $badge = 'bg-danger';
                                } elseif ($type === 'connect_failed') {
                                    $badge = 'bg-warning text-dark';
                                } elseif (str_starts_with($type, 'favorite')) {
                                    $badge = 'bg-warning';
                                }
                                ?>
                                <tr>
                                    <td class="text-muted"><?= htmlspecialchars($createdAt, ENT_QUOTES, 'UTF-8') ?></td>
                                    <td><?= htmlspecialchars($nodeNum, ENT_QUOTES, 'UTF-8') ?></td>
                                    <td>
                                        <span class="badge <?= $badge ?>">
                                            <?= htmlspecialchars($type, ENT_QUOTES, 'UTF-8') ?>
                                        </span>
                                    </td>
                                    <td><?= htmlspecialchars($details, ENT_QUOTES, 'UTF-8') ?></td>
                                </tr>
                            <?php endforeach; ?>
                        <?php endif; ?>
                    </tbody>
                </table>
            </div>
        </div>
    </div>

    <div class="row mt-4" id="system-info-section">
        <div class="col-md-12">
            <div class="card system-card">
                <div class="card-header bg-info text-white d-flex justify-content-between align-items-center">
                    <h6 class="mb-0">
                        <i class="bi bi-raspberry-pi"></i> Información del Sistema - Raspberry Pi
                    </h6>
                    <button class="btn btn-sm btn-light" onclick="refreshSystemInfo()">
                        <i class="bi bi-arrow-clockwise"></i>
                    </button>
                </div>

                <div class="card-body">
                    <div class="row" id="system-info">
                        <div class="col-md-3 mb-3">
                            <div class="card h-100 system-card">
                                <div class="card-body">
                                    <h6 class="card-title"><i class="bi bi-globe"></i> Red</h6>

                                    <p class="mb-1">
                                        <small class="text-muted">IPv4:</small><br>
                                        <?php if (!empty($ipv4_list)): ?>
                                            <?php foreach ($ipv4_list as $ip): ?>
                                                <code class="code-ip d-block mb-1"><?= htmlspecialchars((string)$ip, ENT_QUOTES, 'UTF-8') ?></code>
                                            <?php endforeach; ?>
                                        <?php else: ?>
                                            <span class="text-muted">No disponible</span>
                                        <?php endif; ?>
                                    </p>

                                    <?php if (!empty($ipv6_list)): ?>
                                        <p class="mb-1">
                                            <small class="text-muted">IPv6:</small><br>
                                            <code class="code-ip"><?= htmlspecialchars((string)$ipv6_list[0], ENT_QUOTES, 'UTF-8') ?></code>
                                            <?php if (count($ipv6_list) > 1): ?>
                                                <small class="text-muted d-block">+ <?= count($ipv6_list) - 1 ?> más</small>
                                            <?php endif; ?>
                                        </p>
                                    <?php endif; ?>

                                    <p class="mb-0">
                                        <small class="text-muted">Puerto Web:</small><br>
                                        <span class="badge bg-info">
                                            <?php
                                            $port = (int)($systemInfo['web_port'] ?? 80);
                                            echo $port === 80 ? 'HTTP' : ($port === 443 ? 'HTTPS' : "Port {$port}");
                                            ?>
                                        </span>
                                    </p>
                                </div>
                            </div>
                        </div>

                        <div class="col-md-3 mb-3">
                            <div class="card h-100 system-card">
                                <div class="card-body text-center">
                                    <h6 class="card-title"><i class="bi bi-thermometer-half"></i> Temperatura CPU</h6>
                                    <div class="temp-display mb-2 <?= ((float)$systemInfo['cpu_temp_c'] < 50) ? 'temp-low' : (((float)$systemInfo['cpu_temp_c'] < 70) ? 'temp-medium' : 'temp-high') ?>">
                                        <?= htmlspecialchars((string)$systemInfo['cpu_temp_c'], ENT_QUOTES, 'UTF-8') ?>°C
                                    </div>
                                    <p class="mb-0">
                                        <span class="badge bg-secondary">
                                            <?= htmlspecialchars((string)$systemInfo['cpu_temp_f'], ENT_QUOTES, 'UTF-8') ?>°F
                                        </span>
                                    </p>
                                    <div class="progress mt-2" style="height: 6px;">
                                        <?php
                                        $tempC = (float)($systemInfo['cpu_temp_c'] ?? 0);
                                        $tempPercent = min(max($tempC, 0), 100);
                                        $tempColor = $tempC < 50 ? 'bg-success' : ($tempC < 70 ? 'bg-warning' : 'bg-danger');
                                        ?>
                                        <div class="progress-bar <?= $tempColor ?>" style="width: <?= $tempPercent ?>%"></div>
                                    </div>
                                </div>
                            </div>
                        </div>

                        <div class="col-md-3 mb-3">
                            <div class="card h-100 system-card">
                                <div class="card-body">
                                    <h6 class="card-title"><i class="bi bi-speedometer2"></i> Sistema</h6>
                                    <p class="mb-2">
                                        <i class="bi bi-pc text-primary"></i>
                                        <small class="text-muted">Hostname:</small><br>
                                        <code><?= htmlspecialchars((string)$systemInfo['hostname'], ENT_QUOTES, 'UTF-8') ?></code>
                                    </p>
                                    <p class="mb-2">
                                        <i class="bi bi-code-slash text-success"></i>
                                        <small class="text-muted">PHP:</small><br>
                                        <span class="badge bg-secondary"><?= htmlspecialchars((string)$systemInfo['php_version'], ENT_QUOTES, 'UTF-8') ?></span>
                                    </p>
                                    <p class="mb-0">
                                        <i class="bi bi-clock text-info"></i>
                                        <small class="text-muted">Zona Horaria:</small><br>
                                        <span class="badge bg-info"><?= htmlspecialchars((string)$systemInfo['timezone'], ENT_QUOTES, 'UTF-8') ?></span>
                                    </p>
                                </div>
                            </div>
                        </div>

                        <div class="col-md-3 mb-3">
                            <div class="card h-100 system-card">
                                <div class="card-body">
                                    <h6 class="card-title"><i class="bi bi-cpu"></i> Hardware RPi</h6>
                                    <p class="mb-2">
                                        <small class="text-muted">CPU:</small><br>
                                        <span class="badge bg-secondary text-wrap text-break">
                                            <?= htmlspecialchars((string)($systemInfo['cpu_model'] ?? 'Desconocido'), ENT_QUOTES, 'UTF-8') ?>
                                        </span>
                                    </p>
                                    <?php if (!empty($systemInfo['cpu_board'])): ?>
                                        <p class="mb-2">
                                            <small class="text-muted">Placa:</small><br>
                                            <span class="badge bg-info text-wrap text-break">
                                                <?= htmlspecialchars((string)$systemInfo['cpu_board'], ENT_QUOTES, 'UTF-8') ?>
                                            </span>
                                        </p>
                                    <?php endif; ?>
                                    <?php
                                    $memPercent = (int)($systemInfo['mem_used_percent'] ?? 0);
                                    $memColor = $memPercent >= 85 ? 'bg-danger' : ($memPercent >= 70 ? 'bg-warning' : 'bg-success');
                                    ?>
                                    <p class="mb-1">
                                        <small class="text-muted">Memoria en uso:</small><br>
                                        <strong>
                                            <?= htmlspecialchars((string)($systemInfo['mem_used'] ?? '—'), ENT_QUOTES, 'UTF-8') ?>
                                            / <?= htmlspecialchars((string)($systemInfo['mem_total'] ?? '—'), ENT_QUOTES, 'UTF-8') ?>
                                        </strong>
                                    </p>
                                    <div class="progress mb-3" style="height: 6px;">
                                        <div class="progress-bar <?= $memColor ?>" style="width: <?= min(100, max(0, $memPercent)) ?>%"></div>
                                    </div>
                                    <div class="collapse" id="advanced-system-info">
                                        <div class="border-top pt-2 small">
                                            <p class="mb-1"><small class="text-muted">Núcleos:</small> <?= (int)($systemInfo['cpu_cores'] ?? 0) ?></p>
                                            <p class="mb-1"><small class="text-muted">Disponible:</small> <?= htmlspecialchars((string)($systemInfo['mem_available'] ?? '—'), ENT_QUOTES, 'UTF-8') ?></p>
                                            <p class="mb-1"><small class="text-muted">Kernel:</small> <?= htmlspecialchars((string)($systemInfo['kernel'] ?? '—'), ENT_QUOTES, 'UTF-8') ?></p>
                                            <p class="mb-2"><small class="text-muted">Uptime:</small> <?= htmlspecialchars((string)($systemInfo['uptime'] ?? '—'), ENT_QUOTES, 'UTF-8') ?></p>
                                            <p class="mb-0 text-muted">
                                                Comandos: <code class="code-ip">vcgencmd measure_temp</code>
                                                <code class="code-ip">cat /proc/cpuinfo</code>
                                                <code class="code-ip">free -h</code>
                                            </p>
                                        </div>
                                    </div>
                                    <button class="btn btn-sm btn-outline-primary w-100" type="button"
                                            data-bs-toggle="collapse" data-bs-target="#advanced-system-info"
                                            aria-expanded="false" aria-controls="advanced-system-info">
                                        <i class="bi bi-graph-up"></i> Info Avanzada
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div><!-- /row -->
                </div>
            </div>
        </div>
    </div>

    <div class="row mt-4">
        <div class="col-md-4">
            <div class="card system-card">
                <div class="card-header">
                    <h6 class="mb-0"><i class="bi bi-cpu"></i> Sistema</h6>
                </div>
                <div class="card-body">
                    <p class="mb-1">
                        <strong>PHP:</strong> <?= htmlspecialchars((string)$systemInfo['php_version'], ENT_QUOTES, 'UTF-8') ?>
                    </p>
                    <p class="mb-1">
                        <strong>SQLite:</strong> SQLite 3
                    </p>
                    <p class="mb-0">
                        <strong>Zona:</strong> <?= htmlspecialchars((string)$systemInfo['timezone'], ENT_QUOTES, 'UTF-8') ?>
                    </p>
                </div>
            </div>
        </div>

        <div class="col-md-4">
            <div class="card system-card">
                <div class="card-header">
                    <h6 class="mb-0"><i class="bi bi-graph-up"></i> Estadísticas</h6>
                </div>
                <div class="card-body">
                    <p class="mb-1">
                        <i class="bi bi-diagram-3 text-primary"></i>
                        Nodos totales: <strong><?= (int)($estadisticas['total_nodos'] ?? count($nodos)) ?></strong>
                    </p>
                    <p class="mb-1">
                        <i class="bi bi-check-circle text-success"></i>
                        En línea: <strong><?= (int)($estadisticas['nodos_online'] ?? 0) ?></strong>
                    </p>
                    <p class="mb-0">
                        <i class="bi bi-people text-info"></i>
                        Usuarios: <strong><?= (int)($estadisticas['total_usuarios'] ?? 0) ?></strong>
                    </p>
                </div>
            </div>
        </div>

        <div class="col-md-4">
            <div class="card system-card">
                <div class="card-header">
                    <h6 class="mb-0"><i class="bi bi-info-circle"></i> ChileMon</h6>
                </div>
                <div class="card-body">
                    <p class="mb-1">
                        <i class="bi bi-flag"></i>
                        Versión: <strong><?= htmlspecialchars((string)APP_VERSION, ENT_QUOTES, 'UTF-8') ?></strong>
                    </p>
                    <p class="mb-1">
                        <i class="bi bi-database"></i>
                        Tablas: <strong>2</strong> (nodes, calls)
                    </p>
                    <p class="mb-0">
                        <i class="bi bi-clock"></i>
                        Hora: <strong><span id="live-time"><?= date('H:i:s') ?></span></strong>
                    </p>
                </div>
            </div>
        </div>
    </div>

    <?php require ROOT_PATH . '/public/views/partials/weather-card.php'; ?>

    <?php if (\App\Auth\Auth::isAdmin()) { require ROOT_PATH . '/public/views/partials/echolink-modal.php'; } ?>

    <div class="modal fade" id="favoritesModal" tabindex="-1" aria-hidden="true">
        <div class="modal-dialog modal-lg modal-dialog-centered">
            <div class="modal-content">
                <div class="modal-header">
                    <h5 class="modal-title">
                        <i class="bi bi-star-fill text-warning"></i>
                        Mis nodos favoritos
                    </h5>
                    <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
                </div>
                <div class="modal-body">
                    <form id="favForm" class="row g-3">
                        <div class="col-md-3">
                            <label class="form-label">Nodo ID</label>
                            <input class="form-control" name="node_id" id="fav_node_id" placeholder="Ej: 2002" maxlength="10" required>
                        </div>
                        <div class="col-md-4">
                            <label class="form-label">Información del nodo</label>
                            <input class="form-control" name="alias" id="fav_alias" placeholder="Ej: Serena Link" maxlength="60">
                        </div>
                        <div class="col-md-5">
                            <label class="form-label">Descripción</label>
                            <input class="form-control" name="description" id="fav_desc" placeholder="Ej: Nodo regional 24/7" maxlength="500">
                        </div>

                        <div class="col-12 d-flex gap-2">
                            <button type="submit" class="btn btn-warning">
                                <i class="bi bi-save"></i> Guardar
                            </button>
                            <button type="button" class="btn btn-outline-secondary" id="fav_clear">
                                Limpiar
                            </button>
                        </div>
                    </form>

                    <hr class="my-4">

                    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                        <div class="btn-group btn-group-sm">
                            <button type="button" class="btn btn-outline-success" id="fav_export">
                                <i class="bi bi-download"></i> Descargar lista
                            </button>
                            <button type="button" class="btn btn-outline-info" id="fav_import_btn">
                                <i class="bi bi-upload"></i> Importar lista
                            </button>
                            <input type="file" id="fav_import_file" accept=".json,application/json" class="d-none">
                        </div>
                        <small class="text-muted" id="fav-backup-status">
                            Descargá la lista antes de formatear la Pi y volvé a subirla después.
                        </small>
                    </div>

                    <div class="d-flex justify-content-between align-items-center mb-2">
                        <h6 class="mb-0">Mis nodos</h6>
                        <button class="btn btn-sm btn-outline-primary" id="fav_reload">
                            <i class="bi bi-arrow-clockwise"></i>
                        </button>
                    </div>

                    <div class="table-responsive">
                        <table class="table table-sm align-middle">
                            <thead>
                                <tr>
                                    <th>Nodo ID</th>
                                    <th>Información del nodo</th>
                                    <th>Descripción</th>
                                    <th class="text-end">Acciones</th>
                                </tr>
                            </thead>
                            <tbody id="fav_tbody">
                                <tr><td colspan="4" class="text-muted">Cargando...</td></tr>
                            </tbody>
                        </table>
                    </div>

                    <div id="fav-pagination" class="d-flex justify-content-between align-items-center mt-2" style="display:none !important;">
                        <small class="text-muted" id="fav-page-info"></small>
                        <div class="btn-group btn-group-sm">
                            <button class="btn btn-outline-secondary" id="fav-page-prev" disabled>
                                <i class="bi bi-chevron-left"></i>
                            </button>
                            <button class="btn btn-outline-secondary" id="fav-page-next" disabled>
                                <i class="bi bi-chevron-right"></i>
                            </button>
                        </div>
                    </div>

                    <small class="text-muted">
                        Al hacer clic en “Conectar” se pedirá confirmación y volverás al dashboard.
                    </small>
                </div>
            </div>
        </div>
    </div>
</main>

<div class="modal fade modal-chilemon-info" id="audioSettingsModal" tabindex="-1" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered modal-sm">
        <div class="modal-content">
            <div class="modal-header">
                <h5 class="modal-title">
                    <i class="bi bi-sliders text-info"></i>
                    Audio Settings
                </h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
            </div>
            <div class="modal-body">
                <div class="mb-3">
                    <label class="form-label" for="audio-input-device">
                        <i class="bi bi-mic text-warning"></i> Micrófono (entrada)
                    </label>
                    <select class="form-select form-select-sm" id="audio-input-device">
                        <option value="">Automático</option>
                    </select>
                </div>
                <div class="mb-3">
                    <label class="form-label" for="audio-output-device">
                        <i class="bi bi-speaker text-success"></i> Altavoz (salida)
                    </label>
                    <select class="form-select form-select-sm" id="audio-output-device">
                        <option value="">Automático</option>
                    </select>
                    <small class="text-muted">La lista viene del companion de la PC.</small>
                </div>
                <hr>
                <div class="mb-4">
                    <label class="form-label d-flex justify-content-between">
                        <span><i class="bi bi-speaker text-success"></i> RX — Entrada</span>
                        <span class="text-muted" id="rx-gain-value">100%</span>
                    </label>
                    <input type="range" class="form-range audio-slider" id="rx-gain-slider"
                        min="0" max="200" value="100" step="5">
                    <small class="text-muted">Volumen de lo que escuchás</small>
                </div>
                <div class="mb-3">
                    <label class="form-label d-flex justify-content-between">
                        <span><i class="bi bi-mic text-warning"></i> TX — Salida</span>
                        <span class="text-muted" id="tx-gain-value">100%</span>
                    </label>
                    <input type="range" class="form-range audio-slider" id="tx-gain-slider"
                        min="0" max="200" value="100" step="5">
                    <small class="text-muted">Sensibilidad del micrófono</small>
                </div>
                <div class="mb-3">
                    <label class="form-label d-flex justify-content-between">
                        <span><i class="bi bi-mic-fill text-danger"></i> TX — Boost</span>
                        <span class="text-muted" id="tx-boost-value">0 dB</span>
                    </label>
                    <input type="range" class="form-range audio-slider" id="tx-boost-slider"
                        min="0" max="60" value="0" step="1">
                    <small class="text-muted">Refuerzo extra para micrófonos bajos (0 = sin cambio)</small>
                </div>
                <hr>
                <div class="d-flex gap-2">
                    <button class="btn btn-sm btn-outline-secondary flex-fill" id="audio-reset-defaults">
                        <i class="bi bi-arrow-counterclockwise"></i> Restaurar
                    </button>
                    <button class="btn btn-sm btn-outline-info flex-fill" id="audio-test-tone">
                        <i class="bi bi-play-circle"></i> Probar RX
                    </button>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- =========================================
     Settings Modal (PC tools delivered by the dashboard)
     ========================================= -->
<div class="modal fade modal-chilemon-info" id="toolsModal" tabindex="-1" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered modal-lg">
        <div class="modal-content">
            <div class="modal-header">
                <h5 class="modal-title">
                    <i class="bi bi-gear text-warning"></i>
                    Settings — Herramientas
                </h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
            </div>
            <div class="modal-body">
                <p class="small text-muted mb-3">
                    Estas herramientas se descargan y ejecutan en tu PC o en tu teléfono. El dashboard solo entrega el archivo: no puede desinstalar nada por Usted.
                </p>
                <div class="list-group">
                    <div class="list-group-item">
                        <div class="d-flex w-100 justify-content-between">
                            <h6 class="mb-1"><i class="bi bi-play-circle text-success"></i> Iniciar la App Companion</h6>
                            <span class="badge text-bg-secondary">PC Windows</span>
                        </div>
                        <p class="small mb-2">
                            Inicia la App Companion ya instalada en su PC. La primera vez también la deja
                            configurada para iniciarse junto con Windows. Si no está instalada, el archivo se lo avisa.
                        </p>
                        <a class="btn btn-sm btn-outline-success" href="api/companion-script.php?file=start-companion.bat" download="start-companion.bat">
                            <i class="bi bi-download"></i> Descargar start-companion.bat
                        </a>
                    </div>

                    <div class="list-group-item">
                        <div class="d-flex w-100 justify-content-between">
                            <h6 class="mb-1"><i class="bi bi-stop-circle text-primary"></i> Detener la App Companion</h6>
                            <span class="badge text-bg-secondary">PC Windows</span>
                        </div>
                        <p class="small mb-2">
                            Cierra la App Companion que se está ejecutando en su PC (puerto 9093). No desinstala nada ni cambia el
                            inicio automático. La ventana se cierra sola al terminar.
                        </p>
                        <a class="btn btn-sm btn-outline-primary" href="api/companion-script.php?file=stop-companion.bat" download="stop-companion.bat">
                            <i class="bi bi-download"></i> Descargar stop-companion.bat
                        </a>
                    </div>

                    <div class="list-group-item">
                        <div class="d-flex w-100 justify-content-between">
                            <h6 class="mb-1"><i class="bi bi-trash3 text-danger"></i> Desinstalador de la App Companion</h6>
                            <span class="badge text-bg-secondary">PC Windows</span>
                        </div>
                        <p class="small mb-2">
                            Se descargará un archivo <code>.bat</code> autocontenido que muestra el plan con <code>--dry-run</code>, le permitira desinstalar la App Companion y
                            pedirá confirmación en la PC y eliminara todo lo relacionado con Chilemon en su PC: borra config, logs, código y autostart. Para ejecutarlo, dele doble clic y confirme. No requiere permisos de administrador.
                        </p>
                        <button type="button" class="btn btn-sm btn-outline-danger" onclick="downloadCompanionUninstaller()">
                            <i class="bi bi-download"></i> Descargar desinstalador
                        </button>
                    </div>

                    <div class="list-group-item">
                        <div class="d-flex w-100 justify-content-between">
                            <h6 class="mb-1"><i class="bi bi-trash3 text-danger"></i> Desinstalador de la App Companion</h6>
                            <span class="badge text-bg-success">Android</span>
                        </div>
                        <p class="small mb-2">
                            Se descargará un APK mínimo que, al abrirlo, muestra el diálogo de desinstalación del sistema para
                            <strong>ChileMon Companion</strong>. Confirmá "Desinstalar" y queda removido del teléfono. Útil si la app
                            causa algún conflicto y no podés abrirla para desinstalarla desde Ajustes.
                        </p>
                        <button type="button" class="btn btn-sm btn-outline-danger" onclick="downloadAndroidUninstaller()">
                            <i class="bi bi-download"></i> Descargar desinstalador APK
                        </button>
                    </div>
                </div>
            </div>
            <div class="modal-footer">
                <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cerrar</button>
            </div>
        </div>
    </div>
</div>

<!-- =========================================
     Android QR Pairing Modal
     ========================================= -->
<div class="modal fade modal-chilemon-info" id="androidPairModal" tabindex="-1" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered">
        <div class="modal-content">
            <div class="modal-header">
                <h5 class="modal-title">
                    <i class="bi bi-qr-code text-info"></i>
                    Vincular Companion Android
                </h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
            </div>
            <div class="modal-body">
                <p class="small text-muted mb-2">
                    Una sola vez: instalá el APK y escaneá este código. Podés escanearlo
                    <strong>desde la app</strong> (botón <strong>Escanear el código</strong>) o con la
                    <strong>cámara del teléfono</strong>: Android te va a ofrecer abrirlo con
                    ChileMon Companion y pedirte confirmación. La app guarda la IP y el token, y se
                    conecta sola: no necesitás la PC para usarla.
                </p>
                <p class="small text-muted mb-3">
                    Requiere el teléfono en la <strong>misma red local</strong> que el Pi y el servicio
                    <code>chilemon-webrtc</code> corriendo.
                </p>

                <div id="androidPairQr" class="text-center my-3"></div>

                <p id="androidPairDynamic" class="small text-muted d-none">
                    <i class="bi bi-info-circle"></i>
                    El router asigna esta dirección y podría cambiarla. Si la app deja de conectar, volvé a
                    escanear el código. Para evitarlo, reservá esta dirección en el router.
                </p>

                <div id="androidPairError" class="alert alert-danger d-none py-2 small" role="alert"></div>

                <details class="mt-3">
                    <summary class="small text-muted">Cargar los datos a mano</summary>
                    <div class="mt-2">
                        <label class="form-label small mb-1" for="androidPairHost">Host</label>
                        <div class="input-group input-group-sm mb-2">
                            <input type="text" class="form-control" id="androidPairHost" readonly>
                            <button class="btn btn-outline-secondary" type="button"
                                onclick="copyAndroidPairValue('androidPairHost')">Copiar</button>
                        </div>
                        <label class="form-label small mb-1" for="androidPairToken">Token</label>
                        <div class="input-group input-group-sm">
                            <input type="text" class="form-control" id="androidPairToken" readonly>
                            <button class="btn btn-outline-secondary" type="button"
                                onclick="copyAndroidPairValue('androidPairToken')">Copiar</button>
                        </div>
                    </div>
                </details>

                <p class="small text-warning mt-3 mb-0">
                    <i class="bi bi-shield-lock"></i>
                    El QR contiene un token de acceso al puente de audio: no lo compartas ni lo publiques.
                </p>
            </div>
            <div class="modal-footer">
                <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cerrar</button>
            </div>
        </div>
    </div>
</div>

<!-- =========================================
     Registration Modal (Installation Map)
     ========================================= -->
<div class="modal fade" id="regModal" tabindex="-1" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered modal-lg">
        <div class="modal-content">
            <div class="modal-header">
                <h5 class="modal-title">
                    <i class="bi bi-geo-alt-fill text-primary"></i>
                    Registrá tu instalación
                </h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
            </div>
            <div class="modal-body">
                <form id="regForm">
                    <input type="hidden" name="csrf_token" id="regCsrfToken" value="">
                    <input type="hidden" name="registration_token" id="regTokenInput" value="<?= htmlspecialchars($_regLocal['registration_token'] ?? '', ENT_QUOTES, 'UTF-8') ?>">
                    <input type="hidden" name="node_id" value="<?= defined('ASL_NODE') ? htmlspecialchars((string)ASL_NODE, ENT_QUOTES, 'UTF-8') : '' ?>">

                    <div class="row">
                        <!-- Left column: form fields -->
                        <div class="col-md-6">
                            <div class="mb-3">
                                <label class="form-label">Indicativo (callsign)</label>
                                <input type="text" class="form-control" name="callsign" required maxlength="16" placeholder="Ej: CA2IIG">
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Ciudad</label>
                                <input type="text" class="form-control" name="city" required maxlength="100" placeholder="Ej: La Serena">
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Región</label>
                                <input type="text" class="form-control" name="region" maxlength="100" placeholder="Ej: Coquimbo">
                            </div>
                            <div class="mb-3">
                                <label class="form-label">País de origen</label>
                                <select class="form-select" name="country" id="regCountry" required>
                                    <option value="" selected disabled>Seleccioná un país</option>
                                    <option value="af">Afganistán</option>
                                    <option value="al">Albania</option>
                                    <option value="de">Alemania</option>
                                    <option value="ad">Andorra</option>
                                    <option value="ao">Angola</option>
                                    <option value="ai">Anguila</option>
                                    <option value="ag">Antigua y Barbuda</option>
                                    <option value="sa">Arabia Saudí</option>
                                    <option value="dz">Argelia</option>
                                    <option value="ar">Argentina</option>
                                    <option value="am">Armenia</option>
                                    <option value="aw">Aruba</option>
                                    <option value="au">Australia</option>
                                    <option value="at">Austria</option>
                                    <option value="az">Azerbaiyán</option>
                                    <option value="bs">Bahamas</option>
                                    <option value="bh">Bahréin</option>
                                    <option value="bd">Bangladés</option>
                                    <option value="bb">Barbados</option>
                                    <option value="by">Belarús</option>
                                    <option value="be">Bélgica</option>
                                    <option value="bz">Belice</option>
                                    <option value="bj">Benín</option>
                                    <option value="bm">Bermudas</option>
                                    <option value="bo">Bolivia</option>
                                    <option value="bq">Bonaire</option>
                                    <option value="ba">Bosnia y Herzegovina</option>
                                    <option value="bw">Botsuana</option>
                                    <option value="br">Brasil</option>
                                    <option value="bn">Brunéi</option>
                                    <option value="bg">Bulgaria</option>
                                    <option value="bf">Burkina Faso</option>
                                    <option value="bi">Burundi</option>
                                    <option value="bt">Bután</option>
                                    <option value="cv">Cabo Verde</option>
                                    <option value="kh">Camboya</option>
                                    <option value="cm">Camerún</option>
                                    <option value="ca">Canadá</option>
                                    <option value="td">Chad</option>
                                    <option value="cl">Chile</option>
                                    <option value="cn">China</option>
                                    <option value="cy">Chipre</option>
                                    <option value="co">Colombia</option>
                                    <option value="km">Comoras</option>
                                    <option value="kp">Corea del Norte</option>
                                    <option value="kr">Corea del Sur</option>
                                    <option value="ci">Costa de Marfil</option>
                                    <option value="cr">Costa Rica</option>
                                    <option value="hr">Croacia</option>
                                    <option value="cu">Cuba</option>
                                    <option value="cw">Curazao</option>
                                    <option value="dk">Dinamarca</option>
                                    <option value="dm">Dominica</option>
                                    <option value="ec">Ecuador</option>
                                    <option value="eg">Egipto</option>
                                    <option value="sv">El Salvador</option>
                                    <option value="ae">Emiratos Árabes Unidos</option>
                                    <option value="er">Eritrea</option>
                                    <option value="sk">Eslovaquia</option>
                                    <option value="si">Eslovenia</option>
                                    <option value="es">España</option>
                                    <option value="us">Estados Unidos</option>
                                    <option value="ee">Estonia</option>
                                    <option value="sz">Eswatini</option>
                                    <option value="et">Etiopía</option>
                                    <option value="ph">Filipinas</option>
                                    <option value="fi">Finlandia</option>
                                    <option value="fj">Fiyi</option>
                                    <option value="fr">Francia</option>
                                    <option value="ga">Gabón</option>
                                    <option value="gm">Gambia</option>
                                    <option value="ge">Georgia</option>
                                    <option value="gd">Granada</option>
                                    <option value="gr">Grecia</option>
                                    <option value="gl">Groenlandia</option>
                                    <option value="gp">Guadalupe</option>
                                    <option value="gu">Guam</option>
                                    <option value="gt">Guatemala</option>
                                    <option value="gf">Guayana Francesa</option>
                                    <option value="gg">Guernsey</option>
                                    <option value="gn">Guinea</option>
                                    <option value="gq">Guinea Ecuatorial</option>
                                    <option value="gw">Guinea-Bisáu</option>
                                    <option value="gy">Guyana</option>
                                    <option value="ht">Haití</option>
                                    <option value="hn">Honduras</option>
                                    <option value="hk">Hong Kong</option>
                                    <option value="hu">Hungría</option>
                                    <option value="in">India</option>
                                    <option value="id">Indonesia</option>
                                    <option value="iq">Irak</option>
                                    <option value="ir">Irán</option>
                                    <option value="ie">Irlanda</option>
                                    <option value="is">Islandia</option>
                                    <option value="im">Isla de Man</option>
                                    <option value="ax">Islas Åland</option>
                                    <option value="ky">Islas Caimán</option>
                                    <option value="ck">Islas Cook</option>
                                    <option value="fo">Islas Feroe</option>
                                    <option value="fk">Islas Malvinas</option>
                                    <option value="mh">Islas Marshall</option>
                                    <option value="sb">Islas Salomón</option>
                                    <option value="tc">Islas Turcas y caicos</option>
                                    <option value="vg">Islas Vírgenes Británicas</option>
                                    <option value="vi">Islas Vírgenes de EE.UU.</option>
                                    <option value="il">Israel</option>
                                    <option value="it">Italia</option>
                                    <option value="jm">Jamaica</option>
                                    <option value="jp">Japón</option>
                                    <option value="je">Jersey</option>
                                    <option value="jo">Jordania</option>
                                    <option value="kz">Kazajistán</option>
                                    <option value="ke">Kenia</option>
                                    <option value="kg">Kirguistán</option>
                                    <option value="ki">Kiribati</option>
                                    <option value="kw">Kuwait</option>
                                    <option value="la">Laos</option>
                                    <option value="ls">Lesoto</option>
                                    <option value="lv">Letonia</option>
                                    <option value="lb">Líbano</option>
                                    <option value="lr">Liberia</option>
                                    <option value="ly">Libia</option>
                                    <option value="li">Liechtenstein</option>
                                    <option value="lt">Lituania</option>
                                    <option value="lu">Luxemburgo</option>
                                    <option value="mo">Macao</option>
                                    <option value="mk">Macedonia del Norte</option>
                                    <option value="mg">Madagascar</option>
                                    <option value="my">Malasia</option>
                                    <option value="mw">Malaui</option>
                                    <option value="mv">Maldivas</option>
                                    <option value="ml">Malí</option>
                                    <option value="mt">Malta</option>
                                    <option value="ma">Marruecos</option>
                                    <option value="mq">Martinique</option>
                                    <option value="mu">Mauricio</option>
                                    <option value="mr">Mauritania</option>
                                    <option value="yt">Mayotte</option>
                                    <option value="mx">México</option>
                                    <option value="fm">Micronesia</option>
                                    <option value="md">Moldavia</option>
                                    <option value="mc">Mónaco</option>
                                    <option value="mn">Mongolia</option>
                                    <option value="me">Montenegro</option>
                                    <option value="mz">Mozambique</option>
                                    <option value="mm">Birmania</option>
                                    <option value="na">Namibia</option>
                                    <option value="nr">Nauru</option>
                                    <option value="np">Nepal</option>
                                    <option value="ni">Nicaragua</option>
                                    <option value="ne">Níger</option>
                                    <option value="ng">Nigeria</option>
                                    <option value="nu">Niue</option>
                                    <option value="no">Noruega</option>
                                    <option value="nc">Nueva Caledonia</option>
                                    <option value="nz">Nueva Zelanda</option>
                                    <option value="om">Omán</option>
                                    <option value="pk">Pakistán</option>
                                    <option value="pw">Palau</option>
                                    <option value="ps">Palestina</option>
                                    <option value="pa">Panamá</option>
                                    <option value="pg">Papúa Nueva Guinea</option>
                                    <option value="py">Paraguay</option>
                                    <option value="pe">Perú</option>
                                    <option value="pf">Polinesia Francesa</option>
                                    <option value="pl">Polonia</option>
                                    <option value="pt">Portugal</option>
                                    <option value="pr">Puerto Rico</option>
                                    <option value="qa">Qatar</option>
                                    <option value="gb">Reino Unido</option>
                                    <option value="cf">República Centroafricana</option>
                                    <option value="cz">República Checa</option>
                                    <option value="cg">República del Congo</option>
                                    <option value="cd">República Democrática del Congo</option>
                                    <option value="do">República Dominicana</option>
                                    <option value="re">Reunión</option>
                                    <option value="rw">Ruanda</option>
                                    <option value="ro">Rumania</option>
                                    <option value="ru">Rusia</option>
                                    <option value="ws">Samoa</option>
                                    <option value="as">Samoa Americana</option>
                                    <option value="bl">San Bartolomé</option>
                                    <option value="kn">San Cristóbal y Nieves</option>
                                    <option value="sm">San Marino</option>
                                    <option value="mf">San Martín</option>
                                    <option value="pm">San Pedro y Miquelón</option>
                                    <option value="vc">San Vicente y las Granadinas</option>
                                    <option value="lc">Santa Lucía</option>
                                    <option value="sh">Santa Elena</option>
                                    <option value="st">Santo Tomé y Príncipe</option>
                                    <option value="eh">Sahara Occidental</option>
                                    <option value="sn">Senegal</option>
                                    <option value="rs">Serbia</option>
                                    <option value="sc">Seychelles</option>
                                    <option value="sl">Sierra Leona</option>
                                    <option value="sg">Singapur</option>
                                    <option value="sy">Siria</option>
                                    <option value="so">Somalia</option>
                                    <option value="lk">Sri Lanka</option>
                                    <option value="za">Sudáfrica</option>
                                    <option value="sd">Sudán</option>
                                    <option value="ss">Sudán del Sur</option>
                                    <option value="se">Suecia</option>
                                    <option value="ch">Suiza</option>
                                    <option value="sr">Surinam</option>
                                    <option value="th">Tailandia</option>
                                    <option value="tw">Taiwán</option>
                                    <option value="tz">Tanzania</option>
                                    <option value="tl">Timor Oriental</option>
                                    <option value="tg">Togo</option>
                                    <option value="tk">Tokelau</option>
                                    <option value="to">Tonga</option>
                                    <option value="tt">Trinidad y Tobago</option>
                                    <option value="tn">Túnez</option>
                                    <option value="tm">Turkmenistán</option>
                                    <option value="tr">Turquía</option>
                                    <option value="tv">Tuvalu</option>
                                    <option value="ua">Ucrania</option>
                                    <option value="ug">Uganda</option>
                                    <option value="uy">Uruguay</option>
                                    <option value="uz">Uzbekistán</option>
                                    <option value="vu">Vanuatu</option>
                                    <option value="va">Vaticano</option>
                                    <option value="ve">Venezuela</option>
                                    <option value="vn">Vietnam</option>
                                    <option value="wf">Wallis y Futuna</option>
                                    <option value="ye">Yemen</option>
                                    <option value="dj">Yibuti</option>
                                    <option value="zm">Zambia</option>
                                    <option value="zw">Zimbabue</option>
                                </select>
                                <div class="form-text">La búsqueda de direcciones se limitará a este país.</div>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Dirección exacta</label>
                                <div class="input-group">
                                    <input type="text" class="form-control" id="regAddress" placeholder="Ej: Av. Principal 123" autocomplete="off">
                                    <span class="input-group-text" id="regAddrSpinner" style="display:none;">
                                        <span class="spinner-border spinner-border-sm"></span>
                                    </span>
                                </div>
                                <div id="regGeocodeStatus" class="form-text"></div>
                            </div>
                            <div class="row mb-3">
                                <div class="col-6">
                                    <label class="form-label">Latitud</label>
                                    <input type="text" class="form-control" name="lat" id="regLat" required placeholder="-33.45" inputmode="decimal" autocomplete="off">
                                </div>
                                <div class="col-6">
                                    <label class="form-label">Longitud</label>
                                    <input type="text" class="form-control" name="lng" id="regLng" required placeholder="-70.65" inputmode="decimal" autocomplete="off">
                                </div>
                            </div>
                            <p class="text-muted small mb-0">
                                <i class="bi bi-info-circle"></i>
                                Los datos se enviarán al hub central de ChileMon y se publicarán automáticamente en el mapa comunitario. Podés actualizarlos registrándote nuevamente con el mismo token.
                            </p>
                        </div>

                        <!-- Right column: map -->
                        <div class="col-md-6">
                            <label class="form-label">Ubicación <span class="text-muted small">(arrastrá el marcador para ajustar)</span></label>
                            <div id="regMap" style="height:350px;border-radius:0.375rem;border:1px solid #dee2e6;z-index:1;"></div>
                        </div>
                    </div>

                    <div id="regFormFeedback" class="d-none"></div>
                </form>
            </div>
            <div class="modal-footer">
                <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancelar</button>
                <button type="button" class="btn btn-primary" id="regSubmitBtn">
                    <i class="bi bi-send"></i> Enviar registro
                </button>
            </div>
        </div>
    </div>
</div>

<!-- =========================================
     Update Modal (One-Click Update)
     ========================================= -->
<div class="modal fade" id="updateModal" tabindex="-1" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered modal-lg">
        <div class="modal-content">
            <div class="modal-header">
                <h5 class="modal-title">
                    <i class="bi bi-arrow-up-circle text-warning"></i>
                    Actualización disponible
                </h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
            </div>
            <div class="modal-body">
                <div id="update-modal-body">
                    <p class="text-muted">Verificando actualizaciones...</p>
                </div>
                <div id="update-result" class="d-none"></div>
            </div>
            <div class="modal-footer">
                <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancelar</button>
                <button type="button" class="btn btn-warning" id="btn-confirm-update">
                    <i class="bi bi-arrow-up-circle"></i> Actualizar ahora
                </button>
            </div>
        </div>
    </div>
</div>

<script>
(function () {
    'use strict';

    var modalEl = document.getElementById('regModal');
    if (!modalEl) return;

    var form     = document.getElementById('regForm');
    var submitBtn = document.getElementById('regSubmitBtn');
    var feedback  = document.getElementById('regFormFeedback');

    var registerUrl = '<?= HUB_MODE
        ? rtrim(BASE_URL, '/') . '/api/map/register.php'
        : rtrim(HUB_URL, '/') . '/api/map/register.php' ?>';
    var mapUrl = '<?= HUB_MODE
        ? rtrim(BASE_URL, '/') . '/map.php'
        : rtrim(HUB_URL, '/') . '/map.php' ?>';

    var tokenInput = document.getElementById('regTokenInput');
    var nodeInput = form.querySelector('input[name="node_id"]');
    var tokenKey = 'chilemon_reg_token_' + (nodeInput ? nodeInput.value : '');
    if (tokenInput && tokenInput.value === '') {
        tokenInput.value = localStorage.getItem(tokenKey) || '';
    }

    var regMap = null;
    var regMarker = null;
    var regMapInitialized = false;

    function initRegMap() {
        if (regMapInitialized) return;
        var mapEl = document.getElementById('regMap');
        if (!mapEl || mapEl.offsetHeight === 0) return;

        regMap = L.map(mapEl, {
            center: [-33.45, -70.65],
            zoom: 5,
            attributionControl: true,
        });

        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            maxZoom: 19,
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors',
        }).addTo(regMap);

        // Fix map rendering after modal transition
        setTimeout(function () { regMap.invalidateSize(); }, 300);

        regMap.on('click', function (e) {
            var lat = e.latlng.lat.toFixed(4);
            var lng = e.latlng.lng.toFixed(4);
            document.getElementById('regLat').value = lat;
            document.getElementById('regLng').value = lng;

            if (regMarker) {
                regMarker.setLatLng(e.latlng);
            } else {
                regMarker = L.marker(e.latlng, { draggable: true }).addTo(regMap);
                regMarker.on('dragend', function () {
                    var pos = regMarker.getLatLng();
                    document.getElementById('regLat').value = pos.lat.toFixed(4);
                    document.getElementById('regLng').value = pos.lng.toFixed(4);
                });
            }
        });

        regMapInitialized = true;
    }

    function updateMarkerFromInputs() {
        var lat = parseFloat(document.getElementById('regLat').value.replace(',', '.'));
        var lng = parseFloat(document.getElementById('regLng').value.replace(',', '.'));
        if (isNaN(lat) || isNaN(lng)) return;
        if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return;
        if (!regMap) return;

        var ll = L.latLng(lat, lng);

        if (regMarker) {
            regMarker.setLatLng(ll);
        } else {
            regMarker = L.marker(ll, { draggable: true }).addTo(regMap);
            regMarker.on('dragend', function () {
                var pos = regMarker.getLatLng();
                document.getElementById('regLat').value = pos.lat.toFixed(4);
                document.getElementById('regLng').value = pos.lng.toFixed(4);
            });
        }
        regMap.setView(ll, regMap.getZoom());
    }

    /* ---- Address geocoding (Nominatim OSM) ---- */
    var regAddress    = document.getElementById('regAddress');
    var regAddrStatus = document.getElementById('regGeocodeStatus');
    var regAddrSpin   = document.getElementById('regAddrSpinner');
    var geocodeTimer  = null;

    function geocodeAddress() {
        var q = regAddress.value.trim();
        var country = document.getElementById('regCountry').value;
        if (country === '') {
            regAddrSpin.style.display = 'none';
            regAddrStatus.innerHTML = '<span class="text-muted">Elegí un país para buscar la dirección.</span>';
            return;
        }
        if (q.length < 4) {
            regAddrStatus.textContent = '';
            return;
        }

        regAddrSpin.style.display = 'inline-flex';
        regAddrStatus.innerHTML = '<span class="text-muted">Buscando dirección…</span>';

        fetch('https://nominatim.openstreetmap.org/search?format=json&q='
            + encodeURIComponent(q) + '&countrycodes=' + encodeURIComponent(country) + '&limit=1')
        .then(function (r) { return r.json(); })
        .then(function (data) {
            regAddrSpin.style.display = 'none';
            if (data && data.length > 0) {
                var lat = parseFloat(data[0].lat);
                var lng = parseFloat(data[0].lon);
                document.getElementById('regLat').value = lat.toFixed(4);
                document.getElementById('regLng').value = lng.toFixed(4);
                updateMarkerFromInputs();
                if (regMap) regMap.setView([lat, lng], 16);
                regAddrStatus.innerHTML = '<span class="text-success">✓ '
                    + (data[0].display_name.split(',')[0] || 'Ubicación encontrada')
                    + '</span>';
            } else {
                regAddrStatus.innerHTML = '<span class="text-warning">⚠ No se encontró la dirección. Ajustá el marcador manualmente.</span>';
            }
        })
        .catch(function () {
            regAddrSpin.style.display = 'none';
            regAddrStatus.innerHTML = '<span class="text-danger">✗ Error al buscar dirección</span>';
        });
    }

    regAddress.addEventListener('input', function () {
        clearTimeout(geocodeTimer);
        geocodeTimer = setTimeout(geocodeAddress, 1000);
    });

    // Re-run the restricted search when the country of origin changes
    document.getElementById('regCountry').addEventListener('change', function () {
        clearTimeout(geocodeTimer);
        geocodeTimer = setTimeout(geocodeAddress, 300);
    });
    /* ---- End address geocoding ---- */

    // Populate CSRF token when modal opens
    modalEl.addEventListener('show.bs.modal', function () {
        var meta = document.querySelector('meta[name="csrf-token"]');
        if (meta) {
            document.getElementById('regCsrfToken').value = meta.getAttribute('content');
        }
    });

    // Init map when modal is fully shown
    modalEl.addEventListener('shown.bs.modal', function () {
        initRegMap();
    });

    // Update marker when user types coordinates
    document.getElementById('regLat').addEventListener('input', updateMarkerFromInputs);
    document.getElementById('regLng').addEventListener('input', updateMarkerFromInputs);

    submitBtn.addEventListener('click', function () {
        if (document.getElementById('regCountry').value === '') {
            feedback.className = 'alert alert-danger mt-3';
            feedback.textContent = '❌ Seleccioná el país de origen.';
            return;
        }
        var formData = new FormData(form);

        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span> Enviando...';
        feedback.className = 'd-none';

        fetch(registerUrl, {
            method: 'POST',
            body: formData,
        })
        .then(function (resp) {
            return resp.json().then(function (data) {
                return { status: resp.status, data: data };
            });
        })
        .then(function (result) {
            if (result.data.ok) {
                var issuedToken = result.data.registration_token || '';
                if (issuedToken !== '') {
                    localStorage.setItem(tokenKey, issuedToken);
                    if (tokenInput) {
                        tokenInput.value = issuedToken;
                    }
                }
                feedback.className = 'alert alert-success mt-3';
                feedback.textContent = '✅ Registro publicado. ';
                var link = document.createElement('a');
                link.href = mapUrl;
                link.target = '_blank';
                link.rel = 'noopener noreferrer';
                link.textContent = 'Ver en el mapa';
                feedback.appendChild(link);
            } else {
                feedback.className = 'alert alert-danger mt-3';
                feedback.textContent = '❌ ' + (result.data.error || 'Error desconocido');
            }
        })
        .catch(function (err) {
            feedback.className = 'alert alert-danger mt-3';
            feedback.textContent = '❌ Error de conexión: ' + err.message;
        })
        .finally(function () {
            submitBtn.disabled = false;
            submitBtn.innerHTML = '<i class="bi bi-send"></i> Enviar registro';
        });
    });
})();
</script>

<script>
function downloadCompanion() {
    // Descargar el instalador .bat con la config pre-generada (IP del Pi y secreto IAX2)
    const link = document.createElement('a');
    link.href = 'api/companion-download.php';
    link.download = 'chilemon-companion-install.bat';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    
    // Mostrar instrucciones de la instalación en un solo paso
    alert(
        '📥 Instalador descargado: chilemon-companion-install.bat\n\n' +
        'Hacé doble clic en ese archivo desde Descargas. El instalador:\n' +
        '  • baja el código del companion desde GitHub\n' +
        '  • instala numpy y sounddevice con pip\n' +
        '  • guarda la config con la IP del Pi y el secreto IAX2\n' +
        '  • registra el inicio automático y arranca el Companion\n\n' +
        'Después en el dashboard apretá Connect y conectá un nodo para PTT.\n' +
        'si demora boton Refrescar y conectar y en unos segurdos se establece la conexión\n' +
        'Requiere Python 3.11+ e internet en la PC.\n\n' +
        'Para detenerlo o desinstalarlo, usá los .bat en:\n' +
        '%USERPROFILE%\\.chilemon\\src\\companion\\'
    );
}

function downloadAndroidCompanion() {
    // Descarga el APK Android desde el propio nodo (sideload, sin Play Store).
    // El endpoint valida sesión y entrega el APK si ya fue compilado; si no,
    // devuelve JSON con un mensaje claro en vez de un 404 crudo.
    const url = 'api/android-download.php';
    fetch(url, { credentials: 'same-origin' })
        .then(function (res) {
            if (!res.ok) {
                return res.json().then(function (data) {
                    throw new Error(data.error || data.message || ('HTTP ' + res.status));
                }, function () {
                    throw new Error('HTTP ' + res.status);
                });
            }
            return res.blob();
        })
        .then(function (blob) {
            const link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = 'chilemon-companion.apk';
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            URL.revokeObjectURL(link.href);
            alert(
                '📱 APK descargado: chilemon-companion.apk\n\n' +
                'Para instalarlo en el teléfono:\n' +
                '  • pasá el archivo al Android (cable, Drive, etc.)\n' +
                '  • habilitá "Instalar apps desconocidas" para el navegador/gestor\n' +
                '  • abrilo y aceptá el permiso de micrófono\n' +
                '  • tocá "Escanear el código" y apuntá al QR del panel\n' +
                '    (Companion App → Android: vincular con QR)\n\n' +
                'Requiere el servicio chilemon-webrtc corriendo en el Pi.'
            );
        })
        .catch(function (err) {
            alert(
                '📱 El APK de Android todavía no está disponible en este nodo.\n\n' +
                (err && err.message ? err.message : '') + '\n\n' +
                'Compilá el proyecto en android/ y colocá el APK en el servidor ' +
                'para habilitar la descarga directa.'
            );
        });
}

function downloadAndroidUninstaller() {
    // Desinstalador APK: abre el diálogo de desinstalación del sistema para el
    // Companion. Es el equivalente Android del .bat de Windows.
    const url = 'api/android-uninstall-download.php';
    fetch(url, { credentials: 'same-origin' })
        .then(function (res) {
            if (!res.ok) {
                return res.json().then(function (data) {
                    throw new Error(data.error || data.message || ('HTTP ' + res.status));
                }, function () {
                    throw new Error('HTTP ' + res.status);
                });
            }
            return res.blob();
        })
        .then(function (blob) {
            const link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = 'chilemon-companion-uninstall.apk';
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            URL.revokeObjectURL(link.href);
            alert(
                '🧹 Desinstalador descargado: chilemon-companion-uninstall.apk\n\n' +
                'Para quitar el Companion del teléfono:\n' +
                '  • instalá este APK (igual que el Companion)\n' +
                '  • abrilo: muestra el diálogo de desinstalación del sistema\n' +
                '  • confirmá "Desinstalar"\n\n' +
                'No borra nada más: solo desinstala ChileMon Companion.'
            );
        })
        .catch(function (err) {
            alert(
                '🧹 El desinstalador Android todavía no está disponible en este nodo.\n\n' +
                (err && err.message ? err.message : '') + '\n\n' +
                'Compilá el módulo android/uninstaller y colocá el APK en el servidor.'
            );
        });
}

function downloadCompanionUninstaller() {
    const link = document.createElement('a');
    link.href = 'api/companion-uninstall.php';
    link.download = 'chilemon-companion-uninstall.bat';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);

    alert(
        '📥 Desinstalador descargado: chilemon-companion-uninstall.bat\n\n' +
        'Hacé doble clic en ese archivo desde Descargas. El script:\n' +
        '  • baja el código del companion desde GitHub\n' +
        '  • muestra QUÉ se va a borrar (--dry-run)\n' +
        '  • te pide confirmación en la PC\n' +
        '  • recién entonces borra config, logs, código y autostart\n\n' +
        'Para quitar también la regla de firewall "ChileMon Companion IAX2",\n' +
        'ejecutá el .bat con clic derecho → Ejecutar como administrador.\n\n' +
        'Si querés conservar config y logs, ejecutá desde %USERPROFILE%\\.chilemon\\src:\n' +
        'python -m companion.uninstall --keep-config'
    );
}

// -- Android QR pairing -------------------------------------------------
// The QR encodes a one-time pairing payload the app consumes:
//   chilemon://pair?host=<host>&token=<user:hex>
// Host/token come from the authenticated dashboard, never from the app.

function chilemonPairingPayload(host, token) {
    return 'chilemon://pair?host=' + encodeURIComponent(host) +
        '&token=' + encodeURIComponent(token);
}

// The app dials :9091 when no port is given. Spell the port out only when the
// bridge uses another one, so pairing does not land on a closed socket. IPv6
// literals need brackets once a port is appended.
function chilemonPairingHost(baseHost, wsPort) {
    var port = parseInt(wsPort, 10);
    if (!port || port === 9091) return baseHost;
    var ipv6 = baseHost.indexOf(':') >= 0 && baseHost.charAt(0) !== '[';
    return (ipv6 ? '[' + baseHost + ']' : baseHost) + ':' + port;
}

function renderAndroidPairingQr() {
    var box = document.getElementById('androidPairQr');
    if (!box) return;

    var err = document.getElementById('androidPairError');
    if (err) err.classList.add('d-none');
    var dynamicHint = document.getElementById('androidPairDynamic');
    if (dynamicHint) dynamicHint.classList.add('d-none');
    box.innerHTML = '<span class="text-muted small">Generando QR…</span>';

    fetch('api/ptt-ws-token.php', { credentials: 'same-origin' })
        .then(function (res) { return res.json(); })
        .then(function (data) {
            if (!data || !data.ok || !data.token) {
                throw new Error((data && data.error) || 'no se pudo generar el token');
            }

            var host = chilemonPairingHost(
                (data.server_ip && data.server_ip !== '')
                    ? data.server_ip
                    : window.location.hostname,
                data.ws_port
            );
            var payload = chilemonPairingPayload(host, data.token);

            box.innerHTML = '';
            if (typeof QRCode === 'undefined') {
                box.innerHTML = '<span class="text-danger small">Falta qrcode.min.js en el servidor.</span>';
            } else {
                new QRCode(box, {
                    text: payload,
                    width: 240,
                    height: 240,
                    correctLevel: QRCode.CorrectLevel.M
                });
            }

            var hostField = document.getElementById('androidPairHost');
            var tokenField = document.getElementById('androidPairToken');
            if (hostField) hostField.value = host;
            if (tokenField) tokenField.value = data.token;
            if (dynamicHint) dynamicHint.classList.toggle('d-none', data.server_ip_fixed !== false);
        })
        .catch(function (e) {
            box.innerHTML = '';
            if (err) {
                err.textContent = 'No se pudo generar el QR: ' + e.message;
                err.classList.remove('d-none');
            }
        });
}

function copyAndroidPairValue(id) {
    var el = document.getElementById(id);
    if (!el) return;
    el.select();
    if (navigator.clipboard) {
        navigator.clipboard.writeText(el.value).catch(function () {});
    } else {
        document.execCommand('copy');
    }
}

document.addEventListener('DOMContentLoaded', function () {
    var modal = document.getElementById('androidPairModal');
    if (modal) modal.addEventListener('shown.bs.modal', renderAndroidPairingQr);
});

</script>

<div class="modal fade modal-chilemon-info" id="remoteNodesModal" tabindex="-1" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered modal-lg">
        <div class="modal-content">
            <div class="modal-header">
                <h5 class="modal-title">
                    <i class="bi bi-diagram-3-fill text-info"></i>
                    Red remota visible — Nodo <span id="remoteNodesModalNode" class="font-monospace text-info">--</span>
                </h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
            </div>

            <div class="modal-body">
                <p class="text-muted mb-3" id="remoteNodesModalSummary">
                    Sin datos.
                </p>

                <div class="table-responsive">
                    <table class="table table-sm align-middle mb-0">
                        <thead>
                            <tr>
                                <th style="width: 120px;">Nodo</th>
                                <th>Relación</th>
                            </tr>
                        </thead>
                        <tbody id="remoteNodesModalBody">
                            <tr>
                                <td colspan="2" class="text-muted">Sin nodos visibles.</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>
</div>


<!-- =========================================
     PTT Widget — WebRTC Audio Bridge
     Initialized by ptt-widget.js
     ========================================= -->
<div id="ptt-widget-container">
    <!-- The PTTWidget class creates its own DOM inside #ptt-widget -->
</div>

<?php
require ROOT_PATH . '/public/views/partials/footer.php';
require ROOT_PATH . '/public/views/partials/scripts.php';
?>