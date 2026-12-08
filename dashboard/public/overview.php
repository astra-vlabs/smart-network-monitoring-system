<?php
/**
 * SwatchMonitor - Executive Dashboard
 */

require_once __DIR__ . '/../includes/layout.php';
requireAuth();

$deviceStats = getDeviceStats();
$alertStats = getAlertStats();
$trafficSummary = getTrafficSummary();
$bandwidth = getCurrentBandwidth();
$topTalkers = getTopTalkers(5);
$recentAlerts = getAlerts(['status' => 'open'], 5);
$trafficData = getTrafficChartData(null, '1 HOUR');

// Calculate health score (0-100)
$totalDevices = $deviceStats['total'] ?? 0;
$onlineDevices = $deviceStats['online'] ?? 0;
$openAlerts = $alertStats['open'] ?? 0;
$criticalAlerts = $alertStats['critical'] ?? 0;

$healthScore = 100;
if ($totalDevices > 0) {
    $deviceHealth = ($onlineDevices / $totalDevices) * 40;
    $alertPenalty = min(30, ($openAlerts * 3) + ($criticalAlerts * 10));
    $cpuPenalty = max(0, (($trafficSummary['avg_cpu'] ?? 0) - 70) * 0.5);
    $healthScore = max(0, min(100, $deviceHealth + 60 - $alertPenalty - $cpuPenalty));
}
$healthScore = round($healthScore);

// Determine health status
$healthClass = 'excellent';
$healthLabel = 'Excellent';
if ($healthScore < 90) { $healthClass = 'good'; $healthLabel = 'Good'; }
if ($healthScore < 70) { $healthClass = 'warning'; $healthLabel = 'Warning'; }
if ($healthScore < 50) { $healthClass = 'critical'; $healthLabel = 'Critical'; }

// Generate insights
$insights = [];
if ($criticalAlerts > 0) {
    $insights[] = ['type' => 'danger', 'icon' => 'exclamation-triangle-fill', 'title' => "$criticalAlerts Critical Alert(s)", 'desc' => 'Immediate attention required for critical system alerts.'];
}
if (($deviceStats['offline'] ?? 0) > 0) {
    $insights[] = ['type' => 'warning', 'icon' => 'hdd-network', 'title' => ($deviceStats['offline'] ?? 0) . ' Device(s) Offline', 'desc' => 'Some monitored devices are not responding.'];
}
if (($trafficSummary['avg_cpu'] ?? 0) > 70) {
    $insights[] = ['type' => 'warning', 'icon' => 'cpu', 'title' => 'High CPU Usage Detected', 'desc' => 'Average CPU usage is above 70%. Consider investigating.'];
}
if (empty($insights)) {
    $insights[] = ['type' => 'success', 'icon' => 'check-circle-fill', 'title' => 'All Systems Operational', 'desc' => 'Network is running smoothly with no issues detected.'];
}

renderHeader('Dashboard', 'overview');
?>

<!-- Page Header -->
<div class="d-flex justify-content-between align-items-center mb-4">
    <div class="page-header">
        <h1 class="page-title">Network Dashboard</h1>
        <p class="page-subtitle">Real-time overview of your network infrastructure</p>
    </div>
    <div class="d-flex gap-2">
        <span class="badge badge-soft-<?= $healthClass === 'excellent' || $healthClass === 'good' ? 'success' : ($healthClass === 'warning' ? 'warning' : 'danger') ?> px-3 py-2">
            <i class="bi bi-activity me-1"></i>Live Monitoring
        </span>
    </div>
</div>

<!-- Health Score & KPI Row -->
<div class="row mb-4">
    <!-- Network Health Score -->
    <div class="col-xl-3 col-lg-4 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <h5 class="card-title"><i class="bi bi-heart-pulse me-2"></i>Network Health</h5>
            </div>
            <div class="card-body d-flex flex-column align-items-center justify-content-center">
                <div class="sw-health-ring">
                    <svg width="140" height="140" viewBox="0 0 140 140">
                        <circle class="ring-bg" cx="70" cy="70" r="60"></circle>
                        <circle class="ring-progress <?= $healthClass ?>" cx="70" cy="70" r="60"
                                stroke-dasharray="377"
                                stroke-dashoffset="<?= 377 - (377 * $healthScore / 100) ?>"></circle>
                    </svg>
                    <div class="sw-health-value">
                        <div class="value"><?= $healthScore ?></div>
                        <div class="label"><?= $healthLabel ?></div>
                    </div>
                </div>
                <div class="mt-3 text-center">
                    <small class="text-muted">Based on device status, alerts, and resource usage</small>
                </div>
            </div>
        </div>
    </div>

    <!-- KPI Stats -->
    <div class="col-xl-9 col-lg-8">
        <div class="row">
            <!-- Total Devices -->
            <div class="col-xl-3 col-md-6 mb-4">
                <div class="sw-stat-card primary">
                    <div class="sw-stat-icon primary">
                        <i class="bi bi-hdd-stack-fill"></i>
                    </div>
                    <div class="sw-stat-value"><?= $deviceStats['total'] ?? 0 ?></div>
                    <div class="sw-stat-label">Total Devices</div>
                    <a href="devices.php" class="sw-stat-trend neutral">
                        View inventory <i class="bi bi-arrow-right"></i>
                    </a>
                </div>
            </div>

            <!-- Online Devices -->
            <div class="col-xl-3 col-md-6 mb-4">
                <div class="sw-stat-card success">
                    <div class="sw-stat-icon success">
                        <i class="bi bi-check-circle-fill"></i>
                    </div>
                    <div class="sw-stat-value"><?= $deviceStats['online'] ?? 0 ?></div>
                    <div class="sw-stat-label">Online</div>
                    <div class="sw-stat-trend <?= ($deviceStats['offline'] ?? 0) > 0 ? 'down' : 'up' ?>">
                        <i class="bi bi-<?= ($deviceStats['offline'] ?? 0) > 0 ? 'x-circle' : 'check' ?>"></i>
                        <?= $deviceStats['offline'] ?? 0 ?> offline
                    </div>
                </div>
            </div>

            <!-- Open Alerts -->
            <div class="col-xl-3 col-md-6 mb-4">
                <div class="sw-stat-card <?= $criticalAlerts > 0 ? 'danger' : 'warning' ?>">
                    <div class="sw-stat-icon <?= $criticalAlerts > 0 ? 'danger' : 'warning' ?>">
                        <i class="bi bi-bell-fill"></i>
                    </div>
                    <div class="sw-stat-value"><?= $alertStats['open'] ?? 0 ?></div>
                    <div class="sw-stat-label">Open Alerts</div>
                    <a href="alerts.php" class="sw-stat-trend <?= $criticalAlerts > 0 ? 'down' : 'neutral' ?>">
                        <?= $criticalAlerts ?> critical <i class="bi bi-arrow-right"></i>
                    </a>
                </div>
            </div>

            <!-- System Resources -->
            <div class="col-xl-3 col-md-6 mb-4">
                <div class="sw-stat-card info">
                    <div class="sw-stat-icon info">
                        <i class="bi bi-cpu-fill"></i>
                    </div>
                    <div class="sw-stat-value"><?= number_format($trafficSummary['avg_cpu'] ?? 0, 0) ?>%</div>
                    <div class="sw-stat-label">Avg CPU</div>
                    <div class="sw-stat-trend neutral">
                        <i class="bi bi-memory"></i>
                        <?= number_format($trafficSummary['avg_ram'] ?? 0, 0) ?>% RAM
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Bandwidth Row -->
<div class="row mb-4">
    <div class="col-md-6 mb-3">
        <div class="card">
            <div class="card-body">
                <div class="d-flex align-items-center">
                    <div class="flex-shrink-0">
                        <div class="sw-bandwidth-icon upload">
                            <i class="bi bi-arrow-up"></i>
                        </div>
                    </div>
                    <div class="flex-grow-1 ms-3">
                        <div class="text-muted small">Upload Speed</div>
                        <?php if ($bandwidth['has_data']): ?>
                            <h4 class="mb-0"><?= formatBandwidth($bandwidth['upload_bps']) ?></h4>
                            <small class="text-success"><i class="bi bi-activity"></i> Live</small>
                        <?php else: ?>
                            <h4 class="mb-0 text-muted">--</h4>
                            <small class="text-muted">Collecting baseline...</small>
                        <?php endif; ?>
                    </div>
                </div>
            </div>
        </div>
    </div>
    <div class="col-md-6 mb-3">
        <div class="card">
            <div class="card-body">
                <div class="d-flex align-items-center">
                    <div class="flex-shrink-0">
                        <div class="sw-bandwidth-icon download">
                            <i class="bi bi-arrow-down"></i>
                        </div>
                    </div>
                    <div class="flex-grow-1 ms-3">
                        <div class="text-muted small">Download Speed</div>
                        <?php if ($bandwidth['has_data']): ?>
                            <h4 class="mb-0"><?= formatBandwidth($bandwidth['download_bps']) ?></h4>
                            <small class="text-success"><i class="bi bi-activity"></i> Live</small>
                        <?php else: ?>
                            <h4 class="mb-0 text-muted">--</h4>
                            <small class="text-muted">Collecting baseline...</small>
                        <?php endif; ?>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Main Dashboard Row -->
<div class="row mb-4">
    <!-- Traffic Chart -->
    <div class="col-xl-8 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <h5 class="card-title"><i class="bi bi-graph-up me-2"></i>Network Traffic</h5>
                <span class="badge badge-soft-info">Last 60 minutes</span>
            </div>
            <div class="card-body">
                <?php if (empty($trafficData) || array_sum(array_column($trafficData, 'bytes_in')) == 0): ?>
                    <div class="text-center py-5">
                        <i class="bi bi-hourglass-split text-muted" style="font-size: 3rem;"></i>
                        <h6 class="mt-3">Collecting Network Data</h6>
                        <p class="text-muted small mb-0">Traffic metrics will appear here in 1-2 minutes</p>
                        <div class="spinner-border spinner-border-sm text-primary mt-3" role="status">
                            <span class="visually-hidden">Loading...</span>
                        </div>
                    </div>
                <?php else: ?>
                    <div class="sw-chart-container">
                        <canvas id="trafficChart"></canvas>
                    </div>
                <?php endif; ?>
            </div>
        </div>
    </div>

    <!-- Intelligence Insights -->
    <div class="col-xl-4 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <h5 class="card-title"><i class="bi bi-lightbulb me-2"></i>Intelligence</h5>
            </div>
            <div class="card-body">
                <?php foreach ($insights as $insight): ?>
                <div class="sw-insight">
                    <div class="sw-insight-icon <?= $insight['type'] ?>">
                        <i class="bi bi-<?= $insight['icon'] ?>"></i>
                    </div>
                    <div class="sw-insight-content">
                        <div class="sw-insight-title"><?= htmlspecialchars($insight['title']) ?></div>
                        <div class="sw-insight-desc"><?= htmlspecialchars($insight['desc']) ?></div>
                    </div>
                </div>
                <?php endforeach; ?>
            </div>
        </div>
    </div>
</div>

<!-- Device & Alerts Row -->
<div class="row mb-4">
    <!-- Device Status -->
    <div class="col-xl-4 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <h5 class="card-title"><i class="bi bi-pie-chart me-2"></i>Device Status</h5>
            </div>
            <div class="card-body">
                <div class="sw-chart-container sm d-flex justify-content-center align-items-center">
                    <canvas id="deviceChart"></canvas>
                </div>
                <div class="mt-4">
                    <div class="d-flex justify-content-between align-items-center mb-2">
                        <span><span class="sw-device-status online me-2"></span>Online</span>
                        <strong><?= $deviceStats['online'] ?? 0 ?></strong>
                    </div>
                    <div class="d-flex justify-content-between align-items-center mb-2">
                        <span><span class="sw-device-status offline me-2"></span>Offline</span>
                        <strong><?= $deviceStats['offline'] ?? 0 ?></strong>
                    </div>
                    <div class="d-flex justify-content-between align-items-center mb-2">
                        <span><span class="sw-device-status pending me-2"></span>Pending</span>
                        <strong><?= $deviceStats['pending'] ?? 0 ?></strong>
                    </div>
                    <div class="d-flex justify-content-between align-items-center">
                        <span><span class="sw-device-status verified me-2"></span>Verified</span>
                        <strong><?= $deviceStats['verified'] ?? 0 ?></strong>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <!-- Recent Alerts -->
    <div class="col-xl-4 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <h5 class="card-title"><i class="bi bi-exclamation-triangle me-2"></i>Recent Alerts</h5>
                <a href="alerts.php" class="btn btn-sm btn-outline-primary">View All</a>
            </div>
            <div class="card-body p-0">
                <?php if (empty($recentAlerts)): ?>
                    <div class="empty-state">
                        <div class="empty-state-icon">
                            <i class="bi bi-shield-check"></i>
                        </div>
                        <div class="empty-state-title">No Open Alerts</div>
                        <div class="empty-state-desc">All systems are operating normally</div>
                    </div>
                <?php else: ?>
                    <div class="table-responsive">
                        <table class="table mb-0">
                            <tbody>
                                <?php foreach ($recentAlerts as $alert): ?>
                                <tr>
                                    <td style="width: 80px;">
                                        <span class="badge <?= getSeverityBadge($alert['severity']) ?>">
                                            <?= ucfirst($alert['severity']) ?>
                                        </span>
                                    </td>
                                    <td>
                                        <div class="fw-medium"><?= htmlspecialchars(substr($alert['title'], 0, 40)) ?></div>
                                        <small class="text-muted"><?= timeAgo($alert['ts']) ?></small>
                                    </td>
                                </tr>
                                <?php endforeach; ?>
                            </tbody>
                        </table>
                    </div>
                <?php endif; ?>
            </div>
        </div>
    </div>

    <!-- Top Talkers -->
    <div class="col-xl-4 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <h5 class="card-title"><i class="bi bi-arrow-left-right me-2"></i>Top Talkers</h5>
                <span class="badge badge-soft-info">Last Hour</span>
            </div>
            <div class="card-body p-0">
                <?php if (empty($topTalkers)): ?>
                    <div class="empty-state">
                        <div class="empty-state-icon">
                            <i class="bi bi-inbox"></i>
                        </div>
                        <div class="empty-state-title">No Traffic Data</div>
                        <div class="empty-state-desc">NetFlow data will appear here</div>
                    </div>
                <?php else: ?>
                    <div class="table-responsive">
                        <table class="table mb-0">
                            <tbody>
                                <?php foreach ($topTalkers as $i => $talker): ?>
                                <tr>
                                    <td style="width: 40px;">
                                        <span class="badge badge-soft-primary">#<?= $i + 1 ?></span>
                                    </td>
                                    <td>
                                        <code class="font-mono"><?= htmlspecialchars($talker['src_ip']) ?></code>
                                    </td>
                                    <td class="text-end">
                                        <strong><?= formatBytes($talker['total_bytes']) ?></strong>
                                    </td>
                                </tr>
                                <?php endforeach; ?>
                            </tbody>
                        </table>
                    </div>
                <?php endif; ?>
            </div>
        </div>
    </div>
</div>

<script>
// Chart.js global configuration for dark theme
Chart.defaults.color = '#e2e8f0';
Chart.defaults.borderColor = '#334155';

// Traffic Chart
const trafficCtx = document.getElementById('trafficChart').getContext('2d');
const trafficData = <?= json_encode($trafficData) ?>;

const gradient1 = trafficCtx.createLinearGradient(0, 0, 0, 300);
gradient1.addColorStop(0, 'rgba(99, 102, 241, 0.3)');
gradient1.addColorStop(1, 'rgba(99, 102, 241, 0)');

const gradient2 = trafficCtx.createLinearGradient(0, 0, 0, 300);
gradient2.addColorStop(0, 'rgba(16, 185, 129, 0.3)');
gradient2.addColorStop(1, 'rgba(16, 185, 129, 0)');

new Chart(trafficCtx, {
    type: 'line',
    data: {
        labels: trafficData.map(d => d.time.split(' ')[1]),
        datasets: [{
            label: 'Inbound',
            data: trafficData.map(d => d.bytes_in),
            borderColor: '#6366f1',
            backgroundColor: gradient1,
            fill: true,
            tension: 0.4,
            borderWidth: 2,
            pointRadius: 0,
            pointHoverRadius: 5
        }, {
            label: 'Outbound',
            data: trafficData.map(d => d.bytes_out),
            borderColor: '#10b981',
            backgroundColor: gradient2,
            fill: true,
            tension: 0.4,
            borderWidth: 2,
            pointRadius: 0,
            pointHoverRadius: 5
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
            mode: 'index',
            intersect: false
        },
        plugins: {
            legend: {
                position: 'top',
                labels: {
                    usePointStyle: true,
                    padding: 20
                }
            }
        },
        scales: {
            x: {
                grid: { display: false }
            },
            y: {
                beginAtZero: true,
                grid: { color: '#334155' },
                ticks: {
                    callback: function(value) {
                        return formatBytes(value);
                    }
                }
            }
        }
    }
});

// Device Status Chart
const deviceCtx = document.getElementById('deviceChart').getContext('2d');
new Chart(deviceCtx, {
    type: 'doughnut',
    data: {
        labels: ['Online', 'Offline', 'Pending', 'Verified'],
        datasets: [{
            data: [
                <?= $deviceStats['online'] ?? 0 ?>,
                <?= $deviceStats['offline'] ?? 0 ?>,
                <?= $deviceStats['pending'] ?? 0 ?>,
                <?= $deviceStats['verified'] ?? 0 ?>
            ],
            backgroundColor: ['#10b981', '#ef4444', '#f59e0b', '#3b82f6'],
            borderWidth: 0,
            hoverOffset: 10
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: true,
        cutout: '70%',
        plugins: {
            legend: { display: false }
        }
    }
});

function formatBytes(bytes) {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

// Auto-refresh every 60 seconds
setTimeout(function() {
    window.location.reload();
}, 60000);
</script>

<style>
.sw-bandwidth-icon {
    width: 50px;
    height: 50px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.5rem;
}

.sw-bandwidth-icon.upload {
    background: linear-gradient(135deg, rgba(99, 102, 241, 0.1), rgba(99, 102, 241, 0.2));
    color: #6366f1;
}

.sw-bandwidth-icon.download {
    background: linear-gradient(135deg, rgba(16, 185, 129, 0.1), rgba(16, 185, 129, 0.2));
    color: #10b981;
}
</style>

<?php renderFooter(); ?>
