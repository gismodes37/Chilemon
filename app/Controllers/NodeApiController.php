<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Services\AslRptService;
use App\Services\UdpRxProbe;
use App\Asterisk\NodeTracker;
use Throwable;

class NodeApiController
{
    public function getNodes(): array
    {
        try {
            $svc = new AslRptService();

            $rawNodes = (string)$svc->nodes();
            $rawStats = (string)$svc->stats();

            $visibleNodes = AslRptService::parseNodes($rawNodes);
            $directNodes  = AslRptService::parseDirectNodesFromStats($rawStats);
            $connectingNodes = AslRptService::parseConnectingNodes($rawStats, $rawNodes);

            // v0.2.x — Parsear indicadores de actividad RX/TX
            $activity = AslRptService::parseActivity($rawStats);

            // app_rpt's own RX flags are dead on this node ("Signal on input"
            // stays NO, RPT_RXKEYED never fires), so complement them with the
            // kernel UDP packet rate: voice arrives at 72-82 pkt/s while
            // keepalives sit at ~1 pkt/s. Never throws.
            if (empty($activity['rx'])) {
                $activity['rx'] = (new UdpRxProbe())->isRxActive();
            }

            $visibleLookup = array_fill_keys($visibleNodes, true);
            $directLookup  = array_fill_keys($directNodes, true);

            $allNodes = array_values(array_unique(array_merge($visibleNodes, $directNodes)));
            sort($allNodes, SORT_NATURAL);

            $rows = [];
            
            // v0.2.x — Cargar favoritos para el usuario actual
            $favorites = [];
            $userId = \App\Auth\Auth::getUserId();
            if ($userId > 0) {
                try {
                    $db = \App\Core\Database::getConnection();
                    $st = $db->prepare("SELECT node_id, alias, description FROM favorites WHERE user_id = :uid");
                    $st->execute([':uid' => $userId]);
                    $favorites = $st->fetchAll(\PDO::FETCH_ASSOC);
                } catch (\Throwable $e) {
                    error_log("Error cargando favoritos en NodeApiController: " . $e->getMessage());
                    $favorites = [];
                }
            }

            $favMap = [];
            foreach ($favorites as $fav) {
                $favMap[$fav['node_id']] = $fav;
            }

            foreach ($allNodes as $nodeId) {
                $isDirect   = isset($directLookup[$nodeId]);
                $isVisible  = isset($visibleLookup[$nodeId]);
                $isConnecting = in_array((string)$nodeId, $connectingNodes, true);
                $isFav      = isset($favMap[$nodeId]);
                $alias      = (string)($favMap[$nodeId]['alias'] ?? '');
                $favDesc    = (string)($favMap[$nodeId]['description'] ?? '');
                
                // Detectar modo: nodos EchoLink en ASL empiezan con 3 y tienen 7 dígitos
                $isEchoLink = str_starts_with((string)$nodeId, '3') && strlen((string)$nodeId) === 7;
                $mode       = $isEchoLink ? 'EchoLink' : 'ASL';
                
                $nodeInfo = ($alias !== '') ? $alias : ($isEchoLink ? 'EchoLink ' . $nodeId : 'Nodo ' . $nodeId);

                $rows[] = [
                    'node'            => (string)$nodeId,
                    'is_favorite'     => $isFav,
                    'alias'           => $alias,
                    'description'     => $favDesc,
                    'info'            => (string)$nodeInfo,
                    'received'        => '--',
                    'link'            => $isDirect ? 'DIRECTO' : ($isVisible ? 'VISIBLE' : '--'),
                    'direction'       => $isDirect ? 'IN' : '',
                    'connected'       => $isConnecting ? 'Conectando…' : ($isDirect ? 'ACTIVO' : '--'),
                    'mode'            => $mode,
                    'online'          => $isDirect && !$isConnecting,
                    'visibility_type' => $isDirect ? 'direct' : 'visible',
                    'activity'        => $activity,
                ];
            }

            // A link still being set up is not a connection yet.
            (new NodeTracker())->detectChanges(array_values(array_diff($allNodes, $connectingNodes)));

            return [
                'ok'           => true,
                'count'        => count($rows),
                'nodes'        => $rows,
                'activity'     => $activity,
                'visibleNodes' => $visibleNodes,
                'directNodes'  => $directNodes,
                'rawNodes'     => $rawNodes,
                'rawStats'     => $rawStats,
            ];

        } catch (Throwable $e) {
            // Cuando es ejecutado desde stream_nodes.php (SSE), no podemos mandar un 500 si ya se enviaron headers
            if (!headers_sent()) {
                http_response_code(500);
            }
            return ['ok' => false, 'error' => $e->getMessage()];
        }
    }
}
