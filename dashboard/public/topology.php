<?php
/**
 * Network Topology - SwatchMonitor
 * Interactive network visualization and device mapping
 */

require_once __DIR__ . '/../includes/layout.php';
requireAuth();

// Get devices with their status and metrics
$devices = dbQuery("
    SELECT d.*,
        COALESCE(d.name, d.sys_name, d.ip_address) as display_name,
        (SELECT COUNT(*) FROM anomaly_alerts WHERE device_id = d.id AND status = 'open') as alert_count,
        (SELECT AVG(cpu_usage) FROM snmp_metrics WHERE device_id = d.id AND ts >= DATE_SUB(NOW(), INTERVAL 1 HOUR)) as avg_cpu,
        (SELECT AVG(ram_usage) FROM snmp_metrics WHERE device_id = d.id AND ts >= DATE_SUB(NOW(), INTERVAL 1 HOUR)) as avg_ram
    FROM devices d
    WHERE d.status != 'disabled'
    ORDER BY d.status, d.ip_address
");

// Calculate network stats
$totalDevices = count($devices);
$onlineDevices = count(array_filter($devices, fn($d) => $d['status'] === 'online'));
$offlineDevices = count(array_filter($devices, fn($d) => $d['status'] === 'offline'));
$pendingDevices = count(array_filter($devices, fn($d) => $d['status'] === 'pending'));
$totalAlerts = array_sum(array_column($devices, 'alert_count'));

// Network health score
$healthScore = $totalDevices > 0 ? round(($onlineDevices / $totalDevices) * 100) : 100;
if ($totalAlerts > 0) $healthScore -= min(20, $totalAlerts * 2);
$healthScore = max(0, $healthScore);

// Identify gateway/router (INTELLIGENT SELECTION)
$gateway = null;

// Priority 1: Device with device_type = 'router'
foreach ($devices as $device) {
    if ($device['device_type'] === 'router') {
        $gateway = $device;
        break;
    }
}

// Priority 2: Device with 'router' or 'gateway' in description
if (!$gateway) {
    foreach ($devices as $device) {
        if (strpos(strtolower($device['sys_descr'] ?? ''), 'router') !== false ||
            strpos(strtolower($device['sys_descr'] ?? ''), 'gateway') !== false) {
            $gateway = $device;
            break;
        }
    }
}

// Priority 3: Device with IP ending in .1 (common gateway pattern)
if (!$gateway) {
    foreach ($devices as $device) {
        if (preg_match('/\.1$/', $device['ip_address'])) {
            $gateway = $device;
            break;
        }
    }
}

// Priority 4: First online device with highest priority (online > verified > pending)
if (!$gateway && !empty($devices)) {
    $priorityOrder = ['online' => 0, 'verified' => 1, 'pending' => 2, 'offline' => 3];
    usort($devices, function($a, $b) use ($priorityOrder) {
        $aPriority = $priorityOrder[$a['status']] ?? 99;
        $bPriority = $priorityOrder[$b['status']] ?? 99;
        return $aPriority - $bPriority;
    });
    $gateway = $devices[0];
}

// Group devices by type
$deviceTypes = [];
foreach ($devices as $d) {
    $type = detectDeviceType($d);
    if (!isset($deviceTypes[$type])) $deviceTypes[$type] = 0;
    $deviceTypes[$type]++;
}

function detectDeviceType($device) {
    // First check the database device_type field (most authoritative)
    if (!empty($device['device_type']) && $device['device_type'] !== 'other') {
        return $device['device_type'];
    }

    // Fallback to description-based detection
    $desc = strtolower($device['sys_descr'] ?? '');
    if (strpos($desc, 'router') !== false || strpos($desc, 'gateway') !== false) return 'router';
    if (strpos($desc, 'switch') !== false) return 'switch';
    if (strpos($desc, 'firewall') !== false) return 'firewall';
    if (strpos($desc, 'server') !== false) return 'server';
    if (strpos($desc, 'printer') !== false) return 'printer';
    if (strpos($desc, 'wireless') !== false || strpos($desc, 'access point') !== false || strpos($desc, 'access_point') !== false) return 'wireless';
    return 'workstation';
}

renderHeader('Topology', 'topology');
?>

<div class="row mb-4">
    <div class="col">
        <div class="d-flex justify-content-between align-items-center">
            <div>
                <h4 class="mb-1"><i class="bi bi-diagram-3-fill me-2"></i>Network Topology</h4>
                <p class="text-muted mb-0">Interactive visualization of your network infrastructure</p>
            </div>
            <div class="d-flex gap-2">
                <div class="btn-group">
                    <button class="btn btn-outline-secondary active" data-layout="radial" onclick="setLayout('radial')">
                        <i class="bi bi-bullseye me-1"></i>Radial
                    </button>
                    <button class="btn btn-outline-secondary" data-layout="grid" onclick="setLayout('grid')">
                        <i class="bi bi-grid-3x3 me-1"></i>Grid
                    </button>
                </div>
                <button class="btn btn-outline-secondary" onclick="toggleLabels()">
                    <i class="bi bi-tag me-1"></i>Labels
                </button>
                <button class="btn btn-outline-primary" onclick="window.location.reload()">
                    <i class="bi bi-arrow-clockwise"></i>
                </button>
            </div>
        </div>
    </div>
</div>

<!-- Network Health Summary -->
<div class="row mb-4">
    <div class="col-lg-3 col-sm-6 mb-3">
        <div class="sw-stat-card sw-stat-primary">
            <div class="sw-stat-icon">
                <i class="bi bi-hdd-network-fill"></i>
            </div>
            <div class="sw-stat-content">
                <div class="sw-stat-value"><?= $totalDevices ?></div>
                <div class="sw-stat-label">Total Devices</div>
            </div>
        </div>
    </div>
    <div class="col-lg-3 col-sm-6 mb-3">
        <div class="sw-stat-card sw-stat-success">
            <div class="sw-stat-icon">
                <i class="bi bi-wifi"></i>
            </div>
            <div class="sw-stat-content">
                <div class="sw-stat-value"><?= $onlineDevices ?></div>
                <div class="sw-stat-label">Online</div>
            </div>
            <div class="sw-stat-trend">
                <span class="text-success"><?= $totalDevices > 0 ? round(($onlineDevices / $totalDevices) * 100) : 0 ?>% reachable</span>
            </div>
        </div>
    </div>
    <div class="col-lg-3 col-sm-6 mb-3">
        <div class="sw-stat-card sw-stat-<?= $offlineDevices > 0 ? 'danger' : 'secondary' ?>">
            <div class="sw-stat-icon">
                <i class="bi bi-wifi-off"></i>
            </div>
            <div class="sw-stat-content">
                <div class="sw-stat-value"><?= $offlineDevices ?></div>
                <div class="sw-stat-label">Offline</div>
            </div>
            <?php if ($offlineDevices > 0): ?>
            <div class="sw-stat-trend">
                <span class="text-danger"><i class="bi bi-exclamation-triangle"></i> Needs attention</span>
            </div>
            <?php endif; ?>
        </div>
    </div>
    <div class="col-lg-3 col-sm-6 mb-3">
        <div class="sw-stat-card">
            <div class="sw-stat-icon">
                <i class="bi bi-heart-pulse"></i>
            </div>
            <div class="sw-stat-content">
                <div class="sw-stat-value"><?= $healthScore ?>%</div>
                <div class="sw-stat-label">Network Health</div>
            </div>
            <div class="sw-stat-trend">
                <span class="<?= $healthScore >= 80 ? 'text-success' : ($healthScore >= 60 ? 'text-warning' : 'text-danger') ?>">
                    <?= $healthScore >= 80 ? 'Healthy' : ($healthScore >= 60 ? 'Fair' : 'Critical') ?>
                </span>
            </div>
        </div>
    </div>
</div>

<!-- Topology Visualization -->
<div class="row mb-4">
    <div class="col-12">
        <div class="card">
            <div class="card-body p-0">
                <div id="topology-container">
                    <canvas id="topology-canvas"></canvas>

                    <!-- Legend -->
                    <div class="topology-legend">
                        <div class="legend-title">Device Status</div>
                        <div class="legend-items">
                            <div class="legend-item">
                                <span class="legend-dot online"></span>Online
                            </div>
                            <div class="legend-item">
                                <span class="legend-dot offline"></span>Offline
                            </div>
                            <div class="legend-item">
                                <span class="legend-dot verified"></span>Verified
                            </div>
                            <div class="legend-item">
                                <span class="legend-dot pending"></span>Pending
                            </div>
                        </div>
                    </div>

                    <!-- Network Stats Overlay -->
                    <div class="topology-stats">
                        <div class="stat-item">
                            <i class="bi bi-router"></i>
                            <span><?= $deviceTypes['router'] ?? 0 ?> Routers</span>
                        </div>
                        <div class="stat-item">
                            <i class="bi bi-hdd-stack"></i>
                            <span><?= $deviceTypes['server'] ?? 0 ?> Servers</span>
                        </div>
                        <div class="stat-item">
                            <i class="bi bi-pc-display"></i>
                            <span><?= $deviceTypes['workstation'] ?? 0 ?> Workstations</span>
                        </div>
                        <?php if ($totalAlerts > 0): ?>
                        <div class="stat-item alert-stat">
                            <i class="bi bi-exclamation-triangle-fill"></i>
                            <span><?= $totalAlerts ?> Alerts</span>
                        </div>
                        <?php endif; ?>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Device List -->
<div class="row">
    <div class="col-12">
        <div class="card">
            <div class="card-header d-flex justify-content-between align-items-center">
                <span><i class="bi bi-list-ul me-2"></i>Device Inventory</span>
                <span class="badge bg-secondary"><?= $totalDevices ?> devices</span>
            </div>
            <div class="card-body p-0">
                <div class="table-responsive">
                    <table class="table table-hover align-middle mb-0">
                        <thead>
                            <tr>
                                <th>Status</th>
                                <th>Device</th>
                                <th>IP Address</th>
                                <th>Type</th>
                                <th>CPU</th>
                                <th>Memory</th>
                                <th>Alerts</th>
                                <th>Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                            <?php if (empty($devices)): ?>
                            <tr>
                                <td colspan="8" class="text-center py-5">
                                    <i class="bi bi-hdd-network display-4 text-muted mb-3"></i>
                                    <p class="text-muted">No devices discovered yet</p>
                                    <a href="devices.php" class="btn btn-primary">
                                        <i class="bi bi-plus-lg me-1"></i>Add Device
                                    </a>
                                </td>
                            </tr>
                            <?php else: ?>
                            <?php foreach ($devices as $device): ?>
                            <tr class="device-row" data-device-id="<?= $device['id'] ?>">
                                <td>
                                    <span class="status-indicator status-<?= $device['status'] ?>"></span>
                                    <span class="badge <?= getStatusBadge($device['status']) ?>">
                                        <?= ucfirst($device['status']) ?>
                                    </span>
                                </td>
                                <td>
                                    <div class="d-flex align-items-center">
                                        <div class="device-type-icon me-2">
                                            <?= getDeviceTypeIcon(detectDeviceType($device)) ?>
                                        </div>
                                        <div>
                                            <strong><?= htmlspecialchars($device['display_name']) ?></strong>
                                            <?php if ($device['sys_descr']): ?>
                                            <br><small class="text-muted"><?= htmlspecialchars(substr($device['sys_descr'], 0, 40)) ?></small>
                                            <?php endif; ?>
                                        </div>
                                    </div>
                                </td>
                                <td><code class="ip-address"><?= htmlspecialchars($device['ip_address']) ?></code></td>
                                <td><span class="badge bg-secondary"><?= ucfirst(detectDeviceType($device)) ?></span></td>
                                <td>
                                    <?php if ($device['avg_cpu'] !== null): ?>
                                    <div class="metric-bar">
                                        <div class="metric-fill cpu" style="width: <?= min($device['avg_cpu'], 100) ?>%"></div>
                                        <span class="metric-value"><?= round($device['avg_cpu'], 1) ?>%</span>
                                    </div>
                                    <?php else: ?>
                                    <span class="text-muted">-</span>
                                    <?php endif; ?>
                                </td>
                                <td>
                                    <?php if ($device['avg_ram'] !== null): ?>
                                    <div class="metric-bar">
                                        <div class="metric-fill ram" style="width: <?= min($device['avg_ram'], 100) ?>%"></div>
                                        <span class="metric-value"><?= round($device['avg_ram'], 1) ?>%</span>
                                    </div>
                                    <?php else: ?>
                                    <span class="text-muted">-</span>
                                    <?php endif; ?>
                                </td>
                                <td>
                                    <?php if ($device['alert_count'] > 0): ?>
                                    <span class="badge bg-danger pulse-animation"><?= $device['alert_count'] ?></span>
                                    <?php else: ?>
                                    <span class="badge bg-success">0</span>
                                    <?php endif; ?>
                                </td>
                                <td>
                                    <a href="device.php?id=<?= $device['id'] ?>" class="btn btn-sm btn-outline-primary">
                                        <i class="bi bi-eye"></i>
                                    </a>
                                </td>
                            </tr>
                            <?php endforeach; ?>
                            <?php endif; ?>
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Device Detail Modal -->
<div class="modal fade" id="deviceModal" tabindex="-1">
    <div class="modal-dialog modal-lg">
        <div class="modal-content">
            <div class="modal-header">
                <h5 class="modal-title"><i class="bi bi-hdd-network me-2"></i>Device Details</h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
            </div>
            <div class="modal-body" id="deviceModalBody">
                <div class="text-center py-4">
                    <div class="spinner-border text-primary" role="status"></div>
                </div>
            </div>
            <div class="modal-footer">
                <a id="deviceDetailLink" href="#" class="btn btn-primary">
                    <i class="bi bi-box-arrow-up-right me-1"></i>Full Details
                </a>
                <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
            </div>
        </div>
    </div>
</div>

<!-- Tooltip -->
<div id="device-tooltip" class="topology-tooltip"></div>

<?php
function getDeviceTypeIcon($type) {
    $icons = [
        'router' => '<i class="bi bi-router text-primary"></i>',
        'switch' => '<i class="bi bi-box text-info"></i>',
        'firewall' => '<i class="bi bi-shield text-warning"></i>',
        'server' => '<i class="bi bi-hdd-rack text-success"></i>',
        'printer' => '<i class="bi bi-printer text-secondary"></i>',
        'wireless' => '<i class="bi bi-wifi text-info"></i>',
        'workstation' => '<i class="bi bi-pc-display text-secondary"></i>'
    ];
    return $icons[$type] ?? $icons['workstation'];
}
?>

<style>
/* Topology Container */
#topology-container {
    width: 100%;
    height: 550px;
    background: linear-gradient(135deg, var(--sw-bg-primary) 0%, var(--sw-bg-secondary) 100%);
    border-radius: 0 0 12px 12px;
    position: relative;
    overflow: hidden;
}

#topology-canvas {
    width: 100%;
    height: 100%;
    cursor: grab;
}

#topology-canvas:active {
    cursor: grabbing;
}

/* Legend */
.topology-legend {
    position: absolute;
    bottom: 15px;
    left: 15px;
    background: rgba(0, 0, 0, 0.75);
    backdrop-filter: blur(10px);
    padding: 12px 16px;
    border-radius: 10px;
    color: white;
    font-size: 12px;
}

.legend-title {
    font-weight: 600;
    margin-bottom: 8px;
    color: var(--sw-text-secondary);
}

.legend-items {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
}

.legend-item {
    display: flex;
    align-items: center;
    gap: 6px;
}

.legend-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
}

.legend-dot.online { background: var(--sw-success); box-shadow: 0 0 8px var(--sw-success); }
.legend-dot.offline { background: var(--sw-danger); }
.legend-dot.verified { background: var(--sw-info); }
.legend-dot.pending { background: var(--sw-warning); }

/* Stats Overlay */
.topology-stats {
    position: absolute;
    top: 15px;
    right: 15px;
    background: rgba(0, 0, 0, 0.75);
    backdrop-filter: blur(10px);
    padding: 12px 16px;
    border-radius: 10px;
    color: white;
    font-size: 12px;
}

.stat-item {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 4px 0;
}

.stat-item i {
    width: 20px;
    color: var(--sw-text-secondary);
}

.stat-item.alert-stat {
    color: var(--sw-danger);
}

.stat-item.alert-stat i {
    color: var(--sw-danger);
}

/* Device Tooltip */
.topology-tooltip {
    display: none;
    position: fixed;
    background: var(--sw-bg-secondary);
    border: 1px solid var(--sw-border);
    border-radius: 10px;
    padding: 12px 16px;
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
    z-index: 1000;
    min-width: 220px;
    color: var(--sw-text-primary);
}

.topology-tooltip .tt-header {
    font-weight: 600;
    margin-bottom: 8px;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--sw-border);
}

.topology-tooltip .tt-row {
    display: flex;
    justify-content: space-between;
    padding: 3px 0;
    font-size: 12px;
}

.topology-tooltip .tt-label {
    color: var(--sw-text-secondary);
}

/* Status Indicator */
.status-indicator {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-right: 6px;
}

.status-indicator.status-online {
    background: var(--sw-success);
    box-shadow: 0 0 8px var(--sw-success);
}

.status-indicator.status-offline {
    background: var(--sw-danger);
}

.status-indicator.status-verified {
    background: var(--sw-info);
}

.status-indicator.status-pending {
    background: var(--sw-warning);
}

/* Device Type Icon */
.device-type-icon {
    width: 32px;
    height: 32px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--sw-bg-tertiary);
    border-radius: 8px;
    font-size: 16px;
}

/* Metric Bars */
.metric-bar {
    width: 80px;
    height: 20px;
    background: var(--sw-bg-tertiary);
    border-radius: 4px;
    position: relative;
    overflow: hidden;
}

.metric-fill {
    height: 100%;
    border-radius: 4px;
    transition: width 0.3s ease;
}

.metric-fill.cpu {
    background: linear-gradient(90deg, var(--sw-success), var(--sw-warning), var(--sw-danger));
}

.metric-fill.ram {
    background: linear-gradient(90deg, var(--sw-info), var(--sw-primary), var(--sw-danger));
}

.metric-value {
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    font-size: 10px;
    font-weight: 600;
    color: white;
    text-shadow: 0 1px 2px rgba(0,0,0,0.5);
}

/* IP Address */
.ip-address {
    background: var(--sw-bg-tertiary);
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 12px;
}

/* Pulse Animation */
@keyframes pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.5; }
}

.pulse-animation {
    animation: pulse 1.5s infinite;
}

/* Device Row Hover */
.device-row {
    cursor: pointer;
    transition: background 0.2s ease;
}

.device-row:hover {
    background: var(--sw-bg-secondary) !important;
}
</style>

<script>
// Device data from PHP
const devices = <?= json_encode($devices) ?>;
const gateway = <?= json_encode($gateway) ?>;

// Visualization settings
let currentLayout = 'radial';
let showLabels = true;
let canvas, ctx;
let devicePositions = [];
let hoveredDevice = null;
let animationId = null;

// Colors
const colors = {
    online: '#22c55e',
    offline: '#ef4444',
    verified: '#3b82f6',
    pending: '#f59e0b',
    disabled: '#6b7280',
    line: 'rgba(99, 102, 241, 0.3)',
    lineHighlight: 'rgba(99, 102, 241, 0.8)'
};

// Device type icons (using text for canvas)
function getDeviceIcon(device) {
    const desc = (device.sys_descr || '').toLowerCase();
    if (desc.includes('router') || desc.includes('gateway')) return { icon: 'R', color: '#6366f1' };
    if (desc.includes('switch')) return { icon: 'S', color: '#3b82f6' };
    if (desc.includes('firewall')) return { icon: 'F', color: '#f59e0b' };
    if (desc.includes('server')) return { icon: 'SV', color: '#22c55e' };
    if (desc.includes('printer')) return { icon: 'P', color: '#8b5cf6' };
    if (desc.includes('wireless') || desc.includes('access point')) return { icon: 'W', color: '#06b6d4' };
    return { icon: 'PC', color: '#94a3b8' };
}

// Initialize canvas
function initCanvas() {
    canvas = document.getElementById('topology-canvas');
    ctx = canvas.getContext('2d');

    // Set canvas size
    resizeCanvas();

    // Calculate positions
    calculatePositions();

    // Start render loop
    render();

    // Event listeners
    canvas.addEventListener('mousemove', handleMouseMove);
    canvas.addEventListener('click', handleClick);
    canvas.addEventListener('mouseleave', () => {
        hoveredDevice = null;
        hideTooltip();
    });

    window.addEventListener('resize', () => {
        resizeCanvas();
        calculatePositions();
    });
}

function resizeCanvas() {
    const container = canvas.parentElement;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = container.offsetWidth * dpr;
    canvas.height = container.offsetHeight * dpr;
    canvas.style.width = container.offsetWidth + 'px';
    canvas.style.height = container.offsetHeight + 'px';
    ctx.scale(dpr, dpr);
}

function calculatePositions() {
    const width = canvas.offsetWidth;
    const height = canvas.offsetHeight;
    const centerX = width / 2;
    const centerY = height / 2;

    devicePositions = [];

    if (currentLayout === 'radial') {
        const radius = Math.min(width, height) * 0.35;
        const gatewayId = gateway ? gateway.id : null;

        devices.forEach((device, i) => {
            if (device.id === gatewayId) {
                devicePositions.push({ ...device, x: centerX, y: centerY, isGateway: true });
            } else {
                const nonGatewayDevices = devices.filter(d => d.id !== gatewayId);
                const idx = nonGatewayDevices.findIndex(d => d.id === device.id);
                const angle = (2 * Math.PI * idx) / nonGatewayDevices.length - Math.PI / 2;
                devicePositions.push({
                    ...device,
                    x: centerX + radius * Math.cos(angle),
                    y: centerY + radius * Math.sin(angle),
                    isGateway: false
                });
            }
        });
    } else {
        // Grid layout
        const cols = Math.ceil(Math.sqrt(devices.length));
        const rows = Math.ceil(devices.length / cols);
        const cellWidth = (width - 100) / cols;
        const cellHeight = (height - 100) / rows;

        devices.forEach((device, i) => {
            const col = i % cols;
            const row = Math.floor(i / cols);
            devicePositions.push({
                ...device,
                x: 50 + col * cellWidth + cellWidth / 2,
                y: 50 + row * cellHeight + cellHeight / 2,
                isGateway: gateway && device.id === gateway.id
            });
        });
    }
}

function render() {
    const width = canvas.offsetWidth;
    const height = canvas.offsetHeight;

    // Clear canvas
    ctx.clearRect(0, 0, width, height);

    // Draw connections
    if (currentLayout === 'radial' && gateway) {
        const gatewayPos = devicePositions.find(d => d.id === gateway.id);
        if (gatewayPos) {
            devicePositions.forEach(d => {
                if (d.id !== gateway.id) {
                    const isHovered = hoveredDevice && (hoveredDevice.id === d.id || hoveredDevice.id === gateway.id);
                    drawConnection(gatewayPos.x, gatewayPos.y, d.x, d.y, isHovered);
                }
            });
        }
    }

    // Draw devices
    devicePositions.forEach(device => {
        drawDevice(device);
    });

    animationId = requestAnimationFrame(render);
}

function drawConnection(x1, y1, x2, y2, highlight = false) {
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.strokeStyle = highlight ? colors.lineHighlight : colors.line;
    ctx.lineWidth = highlight ? 2 : 1;
    ctx.stroke();
}

function drawDevice(device) {
    const isHovered = hoveredDevice && hoveredDevice.id === device.id;
    const radius = device.isGateway ? 28 : 22;
    const scale = isHovered ? 1.15 : 1;
    const r = radius * scale;

    // Glow effect for online devices
    if (device.status === 'online') {
        ctx.beginPath();
        ctx.arc(device.x, device.y, r + 8, 0, Math.PI * 2);
        const gradient = ctx.createRadialGradient(device.x, device.y, r, device.x, device.y, r + 15);
        gradient.addColorStop(0, 'rgba(34, 197, 94, 0.3)');
        gradient.addColorStop(1, 'rgba(34, 197, 94, 0)');
        ctx.fillStyle = gradient;
        ctx.fill();
    }

    // Background circle
    ctx.beginPath();
    ctx.arc(device.x, device.y, r, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(30, 30, 50, 0.9)';
    ctx.fill();

    // Border
    ctx.strokeStyle = colors[device.status] || colors.disabled;
    ctx.lineWidth = device.isGateway ? 3 : 2;
    ctx.stroke();

    // Icon
    const iconInfo = getDeviceIcon(device);
    ctx.fillStyle = iconInfo.color;
    ctx.font = `bold ${device.isGateway ? 12 : 10}px system-ui`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(iconInfo.icon, device.x, device.y);

    // Alert badge
    if (device.alert_count > 0) {
        const badgeX = device.x + r * 0.7;
        const badgeY = device.y - r * 0.7;
        ctx.beginPath();
        ctx.arc(badgeX, badgeY, 10, 0, Math.PI * 2);
        ctx.fillStyle = colors.offline;
        ctx.fill();
        ctx.fillStyle = 'white';
        ctx.font = 'bold 9px system-ui';
        ctx.fillText(device.alert_count, badgeX, badgeY);
    }

    // Label
    if (showLabels) {
        ctx.fillStyle = 'white';
        ctx.font = '11px system-ui';
        ctx.fillText(truncate(device.display_name, 12), device.x, device.y + r + 15);
        ctx.fillStyle = '#888';
        ctx.font = '9px system-ui';
        ctx.fillText(device.ip_address, device.x, device.y + r + 28);
    }
}

function truncate(str, len) {
    return str.length > len ? str.substring(0, len) + '...' : str;
}

function handleMouseMove(e) {
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;

    const device = devicePositions.find(d => {
        const dx = d.x - x;
        const dy = d.y - y;
        return Math.sqrt(dx * dx + dy * dy) < 30;
    });

    if (device !== hoveredDevice) {
        hoveredDevice = device;
        if (device) {
            showTooltip(e, device);
            canvas.style.cursor = 'pointer';
        } else {
            hideTooltip();
            canvas.style.cursor = 'grab';
        }
    } else if (device) {
        updateTooltipPosition(e);
    }
}

function handleClick(e) {
    if (hoveredDevice) {
        showDeviceModal(hoveredDevice);
    }
}

function showTooltip(e, device) {
    const tooltip = document.getElementById('device-tooltip');
    tooltip.innerHTML = `
        <div class="tt-header">${device.display_name}</div>
        <div class="tt-row"><span class="tt-label">IP Address</span><span>${device.ip_address}</span></div>
        <div class="tt-row"><span class="tt-label">Status</span><span class="badge ${getStatusClass(device.status)}">${device.status}</span></div>
        ${device.avg_cpu !== null ? `<div class="tt-row"><span class="tt-label">CPU</span><span>${device.avg_cpu.toFixed(1)}%</span></div>` : ''}
        ${device.avg_ram !== null ? `<div class="tt-row"><span class="tt-label">Memory</span><span>${device.avg_ram.toFixed(1)}%</span></div>` : ''}
        ${device.alert_count > 0 ? `<div class="tt-row"><span class="tt-label">Alerts</span><span class="badge bg-danger">${device.alert_count}</span></div>` : ''}
    `;
    tooltip.style.display = 'block';
    updateTooltipPosition(e);
}

function updateTooltipPosition(e) {
    const tooltip = document.getElementById('device-tooltip');
    tooltip.style.left = (e.clientX + 15) + 'px';
    tooltip.style.top = (e.clientY + 15) + 'px';
}

function hideTooltip() {
    document.getElementById('device-tooltip').style.display = 'none';
}

function getStatusClass(status) {
    const classes = {
        online: 'bg-success',
        offline: 'bg-danger',
        verified: 'bg-info',
        pending: 'bg-warning text-dark'
    };
    return classes[status] || 'bg-secondary';
}

function showDeviceModal(device) {
    const modal = new bootstrap.Modal(document.getElementById('deviceModal'));
    document.getElementById('deviceDetailLink').href = `device.php?id=${device.id}`;

    document.getElementById('deviceModalBody').innerHTML = `
        <div class="row">
            <div class="col-md-6">
                <table class="table table-sm">
                    <tr><th>Name</th><td>${device.display_name}</td></tr>
                    <tr><th>IP Address</th><td><code>${device.ip_address}</code></td></tr>
                    <tr><th>Status</th><td><span class="badge ${getStatusClass(device.status)}">${device.status}</span></td></tr>
                    <tr><th>Description</th><td>${device.sys_descr || 'N/A'}</td></tr>
                </table>
            </div>
            <div class="col-md-6">
                <table class="table table-sm">
                    <tr><th>SNMP Community</th><td>${device.snmp_community || 'public'}</td></tr>
                    <tr><th>CPU Usage</th><td>${device.avg_cpu ? device.avg_cpu.toFixed(1) + '%' : 'N/A'}</td></tr>
                    <tr><th>Memory Usage</th><td>${device.avg_ram ? device.avg_ram.toFixed(1) + '%' : 'N/A'}</td></tr>
                    <tr><th>Open Alerts</th><td><span class="badge ${device.alert_count > 0 ? 'bg-danger' : 'bg-success'}">${device.alert_count}</span></td></tr>
                </table>
            </div>
        </div>
        ${device.last_seen ? `<p class="text-muted mb-0"><small>Last seen: ${device.last_seen}</small></p>` : ''}
    `;

    modal.show();
}

function setLayout(layout) {
    currentLayout = layout;
    document.querySelectorAll('[data-layout]').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.layout === layout);
    });
    calculatePositions();
}

function toggleLabels() {
    showLabels = !showLabels;
}

// Initialize on DOM load
document.addEventListener('DOMContentLoaded', initCanvas);
</script>

<?php renderFooter(); ?>
