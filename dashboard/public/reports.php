<?php
/**
 * Reports - SwatchMonitor
 * Executive summaries and analytics reporting
 */

require_once __DIR__ . '/../includes/layout.php';
requireAuth();

// Get available report data
$reportPeriods = [7, 14, 30, 90];
$selectedPeriod = isset($_GET['days']) ? intval($_GET['days']) : 7;

// Get network summary
$devices = dbQueryOne("
    SELECT
        COUNT(*) as total,
        SUM(status = 'online') as online,
        SUM(status = 'offline') as offline,
        SUM(status = 'pending') as pending,
        SUM(status = 'verified') as verified
    FROM devices
");

$alerts = dbQueryOne("
    SELECT
        COUNT(*) as total,
        SUM(severity = 'critical') as critical,
        SUM(severity = 'high') as high,
        SUM(severity = 'medium') as medium,
        SUM(severity = 'low') as low,
        SUM(status = 'open') as open_alerts,
        SUM(status = 'resolved') as resolved
    FROM anomaly_alerts
    WHERE ts >= DATE_SUB(NOW(), INTERVAL ? DAY)
", [$selectedPeriod]);

$metrics = dbQueryOne("
    SELECT
        AVG(cpu_usage) as avg_cpu,
        MAX(cpu_usage) as max_cpu,
        AVG(ram_usage) as avg_ram,
        MAX(ram_usage) as max_ram,
        SUM(in_octets) as total_traffic_in,
        SUM(out_octets) as total_traffic_out,
        COUNT(DISTINCT device_id) as active_devices
    FROM snmp_metrics
    WHERE ts >= DATE_SUB(NOW(), INTERVAL ? DAY)
", [$selectedPeriod]);

// Get syslog summary
$syslogStats = dbQueryOne("
    SELECT
        COUNT(*) as total,
        SUM(severity <= 3) as errors,
        SUM(severity = 4) as warnings
    FROM syslog_events
    WHERE ts >= DATE_SUB(NOW(), INTERVAL ? DAY)
", [$selectedPeriod]);

// Get optimization recommendations
// TODO: This feature requires the optimization_recommendations table to be created
$recommendations = [];

// Get capacity forecasts
// TODO: This feature requires the capacity_forecasts table to be created
$forecasts = [];

// Get top talkers (devices with most traffic)
$topTalkers = dbQuery("
    SELECT d.id, COALESCE(d.name, d.sys_name, d.ip_address) as device_name,
           SUM(m.in_octets + m.out_octets) as total_traffic
    FROM devices d
    JOIN snmp_metrics m ON d.id = m.device_id
    WHERE m.ts >= DATE_SUB(NOW(), INTERVAL ? DAY)
    GROUP BY d.id
    ORDER BY total_traffic DESC
    LIMIT 5
", [$selectedPeriod]) ?: [];

// Calculate health score
$totalDevices = intval($devices['total'] ?? 1);
$onlineDevices = intval($devices['online'] ?? 0);
$criticalAlerts = intval($alerts['critical'] ?? 0);
$highAlerts = intval($alerts['high'] ?? 0);
$totalAlerts = intval($alerts['total'] ?? 0);
$resolvedAlerts = intval($alerts['resolved'] ?? 0);

$availability = $totalDevices > 0 ? ($onlineDevices / $totalDevices) * 100 : 0;
$alertPenalty = min(30, ($criticalAlerts * 10 + $highAlerts * 5));
$healthScore = max(0, min(100, $availability - $alertPenalty));

// Resolution rate
$resolutionRate = $totalAlerts > 0 ? round(($resolvedAlerts / $totalAlerts) * 100) : 100;

// Get alert trend data
$alertTrend = dbQuery("
    SELECT DATE(ts) as date,
        COUNT(*) as total,
        SUM(severity = 'critical') as critical,
        SUM(severity = 'high') as high,
        SUM(severity = 'medium') as medium
    FROM anomaly_alerts
    WHERE ts >= DATE_SUB(NOW(), INTERVAL ? DAY)
    GROUP BY date
    ORDER BY date
", [$selectedPeriod]) ?: [];

// Get traffic trend data
$trafficTrend = dbQuery("
    SELECT DATE(ts) as date,
        SUM(in_octets) as traffic_in,
        SUM(out_octets) as traffic_out
    FROM snmp_metrics
    WHERE ts >= DATE_SUB(NOW(), INTERVAL ? DAY)
    GROUP BY date
    ORDER BY date
", [$selectedPeriod]) ?: [];

// Get performance trend
$perfTrend = dbQuery("
    SELECT DATE(ts) as date,
        AVG(cpu_usage) as avg_cpu,
        AVG(ram_usage) as avg_ram
    FROM snmp_metrics
    WHERE ts >= DATE_SUB(NOW(), INTERVAL ? DAY)
    GROUP BY date
    ORDER BY date
", [$selectedPeriod]) ?: [];

// Generate executive insights
$insights = [];
if ($healthScore >= 80) {
    $insights[] = ['type' => 'success', 'icon' => 'shield-check', 'text' => 'Network health is excellent with ' . round($availability, 1) . '% device availability'];
} elseif ($healthScore >= 60) {
    $insights[] = ['type' => 'warning', 'icon' => 'exclamation-triangle', 'text' => 'Network health needs attention - review offline devices and open alerts'];
} else {
    $insights[] = ['type' => 'danger', 'icon' => 'exclamation-octagon', 'text' => 'Critical: Network health is below acceptable levels'];
}

if ($criticalAlerts > 0) {
    $insights[] = ['type' => 'danger', 'icon' => 'bell', 'text' => "$criticalAlerts critical alerts require immediate attention"];
}

if ($resolutionRate >= 80) {
    $insights[] = ['type' => 'success', 'icon' => 'graph-up-arrow', 'text' => "Alert resolution rate of {$resolutionRate}% indicates strong incident response"];
}

$avgCpu = floatval($metrics['avg_cpu'] ?? 0);
if ($avgCpu > 70) {
    $insights[] = ['type' => 'warning', 'icon' => 'cpu', 'text' => 'Average CPU utilization is high (' . round($avgCpu, 1) . '%) - consider capacity planning'];
}

renderHeader('Reports', 'reports');
?>

<div class="row mb-4">
    <div class="col">
        <div class="d-flex justify-content-between align-items-center flex-wrap gap-3">
            <div>
                <h4 class="mb-1"><i class="bi bi-graph-up-arrow me-2"></i>Network Reports</h4>
                <p class="text-muted mb-0">Executive summaries and performance analytics</p>
            </div>
            <div class="d-flex gap-2 flex-wrap">
                <select class="form-select" onchange="location.href='?days='+this.value" style="width: auto;">
                    <?php foreach ($reportPeriods as $period): ?>
                        <option value="<?= $period ?>" <?= $selectedPeriod == $period ? 'selected' : '' ?>>
                            Last <?= $period ?> days
                        </option>
                    <?php endforeach; ?>
                </select>
                <div class="btn-group">
                    <button class="btn btn-outline-primary" onclick="exportReport('json')">
                        <i class="bi bi-filetype-json me-1"></i>JSON
                    </button>
                    <button class="btn btn-outline-primary" onclick="exportReport('csv')">
                        <i class="bi bi-filetype-csv me-1"></i>CSV
                    </button>
                    <button class="btn btn-outline-secondary" onclick="window.print()">
                        <i class="bi bi-printer me-1"></i>Print
                    </button>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Executive Insights -->
<?php if (!empty($insights)): ?>
<div class="row mb-4">
    <div class="col-12">
        <div class="sw-insights-bar">
            <?php foreach ($insights as $insight): ?>
            <div class="sw-insight sw-insight-<?= $insight['type'] === 'danger' ? 'critical' : $insight['type'] ?>">
                <i class="bi bi-<?= $insight['icon'] ?>"></i>
                <span><?= $insight['text'] ?></span>
            </div>
            <?php endforeach; ?>
        </div>
    </div>
</div>
<?php endif; ?>

<!-- Executive Summary Cards -->
<div class="row mb-4">
    <!-- Health Score Card -->
    <div class="col-xl-3 col-lg-4 mb-4">
        <div class="card h-100">
            <div class="card-body text-center">
                <h6 class="text-muted mb-3">Network Health Score</h6>
                <div class="sw-health-ring mx-auto mb-3" style="width: 140px; height: 140px;">
                    <svg viewBox="0 0 36 36" class="circular-chart">
                        <path class="circle-bg" d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"/>
                        <path class="circle health-<?= $healthScore >= 80 ? 'good' : ($healthScore >= 60 ? 'warning' : 'critical') ?>"
                              stroke-dasharray="<?= $healthScore ?>, 100"
                              d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"/>
                        <text x="18" y="20.35" class="percentage"><?= round($healthScore) ?></text>
                    </svg>
                </div>
                <div class="text-<?= $healthScore >= 80 ? 'success' : ($healthScore >= 60 ? 'warning' : 'danger') ?> fw-bold">
                    <?= $healthScore >= 80 ? 'Healthy' : ($healthScore >= 60 ? 'Fair' : 'Critical') ?>
                </div>
                <hr>
                <div class="row text-start">
                    <div class="col-6">
                        <small class="text-muted">Availability</small>
                        <div class="fw-bold"><?= round($availability, 1) ?>%</div>
                    </div>
                    <div class="col-6">
                        <small class="text-muted">Resolution Rate</small>
                        <div class="fw-bold"><?= $resolutionRate ?>%</div>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <!-- Key Metrics -->
    <div class="col-xl-9 col-lg-8 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-speedometer2 me-2"></i>Key Performance Indicators (<?= $selectedPeriod ?>-Day Period)
            </div>
            <div class="card-body">
                <div class="row g-4">
                    <div class="col-md-3 col-6">
                        <div class="sw-kpi-card">
                            <div class="kpi-icon bg-primary-subtle">
                                <i class="bi bi-hdd-network text-primary"></i>
                            </div>
                            <div class="kpi-content">
                                <div class="kpi-value"><?= $devices['total'] ?? 0 ?></div>
                                <div class="kpi-label">Total Devices</div>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-3 col-6">
                        <div class="sw-kpi-card">
                            <div class="kpi-icon bg-success-subtle">
                                <i class="bi bi-wifi text-success"></i>
                            </div>
                            <div class="kpi-content">
                                <div class="kpi-value"><?= $devices['online'] ?? 0 ?></div>
                                <div class="kpi-label">Online</div>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-3 col-6">
                        <div class="sw-kpi-card">
                            <div class="kpi-icon bg-danger-subtle">
                                <i class="bi bi-exclamation-triangle text-danger"></i>
                            </div>
                            <div class="kpi-content">
                                <div class="kpi-value"><?= $alerts['total'] ?? 0 ?></div>
                                <div class="kpi-label">Total Alerts</div>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-3 col-6">
                        <div class="sw-kpi-card">
                            <div class="kpi-icon bg-warning-subtle">
                                <i class="bi bi-clock text-warning"></i>
                            </div>
                            <div class="kpi-content">
                                <div class="kpi-value"><?= $alerts['open_alerts'] ?? 0 ?></div>
                                <div class="kpi-label">Open Alerts</div>
                            </div>
                        </div>
                    </div>
                </div>
                <hr>
                <div class="row g-4">
                    <div class="col-md-3 col-6">
                        <div class="metric-item">
                            <div class="metric-header">
                                <span class="metric-label">Avg CPU</span>
                                <span class="metric-value-sm text-<?= ($metrics['avg_cpu'] ?? 0) > 70 ? 'warning' : 'success' ?>">
                                    <?= round($metrics['avg_cpu'] ?? 0, 1) ?>%
                                </span>
                            </div>
                            <div class="progress" style="height: 6px;">
                                <div class="progress-bar bg-<?= ($metrics['avg_cpu'] ?? 0) > 70 ? 'warning' : 'success' ?>"
                                     style="width: <?= min($metrics['avg_cpu'] ?? 0, 100) ?>%"></div>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-3 col-6">
                        <div class="metric-item">
                            <div class="metric-header">
                                <span class="metric-label">Avg Memory</span>
                                <span class="metric-value-sm text-<?= ($metrics['avg_ram'] ?? 0) > 80 ? 'warning' : 'info' ?>">
                                    <?= round($metrics['avg_ram'] ?? 0, 1) ?>%
                                </span>
                            </div>
                            <div class="progress" style="height: 6px;">
                                <div class="progress-bar bg-<?= ($metrics['avg_ram'] ?? 0) > 80 ? 'warning' : 'info' ?>"
                                     style="width: <?= min($metrics['avg_ram'] ?? 0, 100) ?>%"></div>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-3 col-6">
                        <div class="metric-item">
                            <span class="metric-label">Traffic In</span>
                            <div class="metric-value-lg text-primary">
                                <?= formatBytes($metrics['total_traffic_in'] ?? 0) ?>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-3 col-6">
                        <div class="metric-item">
                            <span class="metric-label">Traffic Out</span>
                            <div class="metric-value-lg text-info">
                                <?= formatBytes($metrics['total_traffic_out'] ?? 0) ?>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Charts Row -->
<div class="row mb-4">
    <div class="col-lg-8 mb-4">
        <div class="card h-100">
            <div class="card-header d-flex justify-content-between align-items-center">
                <span><i class="bi bi-bar-chart me-2"></i>Alert Trend</span>
                <span class="badge bg-secondary"><?= $selectedPeriod ?> days</span>
            </div>
            <div class="card-body">
                <canvas id="alertTrendChart" height="200"></canvas>
            </div>
        </div>
    </div>
    <div class="col-lg-4 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-pie-chart me-2"></i>Alert Distribution
            </div>
            <div class="card-body d-flex align-items-center justify-content-center">
                <canvas id="alertDistChart" height="200"></canvas>
            </div>
        </div>
    </div>
</div>

<!-- Performance & Traffic -->
<div class="row mb-4">
    <div class="col-lg-6 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-cpu me-2"></i>Performance Trend
            </div>
            <div class="card-body">
                <canvas id="perfTrendChart" height="180"></canvas>
            </div>
        </div>
    </div>
    <div class="col-lg-6 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-activity me-2"></i>Traffic Trend
            </div>
            <div class="card-body">
                <canvas id="trafficChart" height="180"></canvas>
            </div>
        </div>
    </div>
</div>

<!-- Recommendations & Forecasts -->
<div class="row mb-4">
    <div class="col-lg-6 mb-4">
        <div class="card h-100">
            <div class="card-header d-flex justify-content-between align-items-center">
                <span><i class="bi bi-lightbulb me-2"></i>Optimization Recommendations</span>
                <span class="badge bg-primary"><?= count($recommendations) ?></span>
            </div>
            <div class="card-body">
                <?php if (empty($recommendations)): ?>
                    <div class="text-center py-4">
                        <i class="bi bi-check-circle display-4 text-success mb-3"></i>
                        <p class="text-muted mb-0">No recommendations at this time</p>
                    </div>
                <?php else: ?>
                    <div class="recommendation-list">
                    <?php foreach ($recommendations as $rec): ?>
                        <div class="recommendation-item priority-<?= $rec['priority'] ?>">
                            <div class="rec-header">
                                <strong><?= htmlspecialchars($rec['title']) ?></strong>
                                <span class="badge bg-<?= $rec['priority'] === 'critical' ? 'danger' : ($rec['priority'] === 'high' ? 'warning text-dark' : 'info') ?>">
                                    <?= strtoupper($rec['priority']) ?>
                                </span>
                            </div>
                            <small class="text-muted"><i class="bi bi-hdd-network me-1"></i><?= htmlspecialchars($rec['device_name'] ?? 'System') ?></small>
                            <p class="rec-desc mb-0"><?= htmlspecialchars($rec['description']) ?></p>
                        </div>
                    <?php endforeach; ?>
                    </div>
                <?php endif; ?>
            </div>
        </div>
    </div>

    <div class="col-lg-6 mb-4">
        <div class="card h-100">
            <div class="card-header d-flex justify-content-between align-items-center">
                <span><i class="bi bi-graph-up-arrow me-2"></i>Capacity Forecasts</span>
                <span class="badge bg-<?= count($forecasts) > 0 ? 'warning' : 'success' ?>"><?= count($forecasts) ?> warnings</span>
            </div>
            <div class="card-body">
                <?php if (empty($forecasts)): ?>
                    <div class="text-center py-4">
                        <i class="bi bi-shield-check display-4 text-success mb-3"></i>
                        <p class="text-muted mb-0">No capacity issues predicted in the next 60 days</p>
                    </div>
                <?php else: ?>
                    <div class="table-responsive">
                        <table class="table table-sm align-middle">
                            <thead>
                                <tr>
                                    <th>Device</th>
                                    <th>Metric</th>
                                    <th>Days Left</th>
                                    <th>Current</th>
                                </tr>
                            </thead>
                            <tbody>
                                <?php foreach ($forecasts as $fc): ?>
                                <tr>
                                    <td>
                                        <a href="device.php?id=<?= $fc['device_id'] ?>" class="text-decoration-none">
                                            <?= htmlspecialchars($fc['device_name'] ?? 'Unknown') ?>
                                        </a>
                                    </td>
                                    <td><span class="badge bg-secondary"><?= strtoupper($fc['metric_name']) ?></span></td>
                                    <td>
                                        <span class="badge bg-<?= $fc['days_until_breach'] <= 7 ? 'danger' : ($fc['days_until_breach'] <= 30 ? 'warning text-dark' : 'info') ?>">
                                            <?= $fc['days_until_breach'] ?> days
                                        </span>
                                    </td>
                                    <td><?= round($fc['current_value'], 1) ?>%</td>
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

<!-- Top Talkers -->
<?php if (!empty($topTalkers)): ?>
<div class="row mb-4">
    <div class="col-12">
        <div class="card">
            <div class="card-header">
                <i class="bi bi-bar-chart-steps me-2"></i>Top Traffic Generators
            </div>
            <div class="card-body">
                <div class="row">
                    <?php
                    $maxTraffic = $topTalkers[0]['total_traffic'] ?? 1;
                    foreach ($topTalkers as $idx => $talker):
                        $pct = ($talker['total_traffic'] / $maxTraffic) * 100;
                    ?>
                    <div class="col-md mb-3">
                        <div class="top-talker-card">
                            <div class="d-flex justify-content-between align-items-center mb-2">
                                <span class="rank">#<?= $idx + 1 ?></span>
                                <a href="device.php?id=<?= $talker['id'] ?>" class="device-name">
                                    <?= htmlspecialchars($talker['device_name']) ?>
                                </a>
                            </div>
                            <div class="traffic-value"><?= formatBytes($talker['total_traffic']) ?></div>
                            <div class="progress" style="height: 4px;">
                                <div class="progress-bar bg-primary" style="width: <?= $pct ?>%"></div>
                            </div>
                        </div>
                    </div>
                    <?php endforeach; ?>
                </div>
            </div>
        </div>
    </div>
</div>
<?php endif; ?>

<style>
/* Insights Bar */
.sw-insights-bar {
    display: flex;
    gap: 1rem;
    flex-wrap: wrap;
}

.sw-insight {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    padding: 0.5rem 1rem;
    border-radius: 8px;
    font-size: 0.875rem;
    background: var(--sw-bg-secondary);
    border-left: 3px solid var(--sw-border);
}

.sw-insight-critical { border-left-color: var(--sw-danger); background: rgba(239, 68, 68, 0.1); }
.sw-insight-warning { border-left-color: var(--sw-warning); background: rgba(245, 158, 11, 0.1); }
.sw-insight-success { border-left-color: var(--sw-success); background: rgba(34, 197, 94, 0.1); }

/* Health Ring */
.sw-health-ring .circular-chart {
    display: block;
    max-width: 100%;
}

.sw-health-ring .circle-bg {
    fill: none;
    stroke: var(--sw-bg-tertiary);
    stroke-width: 3;
}

.sw-health-ring .circle {
    fill: none;
    stroke-width: 3;
    stroke-linecap: round;
    animation: progress 1s ease-out forwards;
}

.sw-health-ring .circle.health-good { stroke: var(--sw-success); }
.sw-health-ring .circle.health-warning { stroke: var(--sw-warning); }
.sw-health-ring .circle.health-critical { stroke: var(--sw-danger); }

.sw-health-ring .percentage {
    fill: var(--sw-text-primary);
    font-family: sans-serif;
    font-size: 0.5em;
    font-weight: bold;
    text-anchor: middle;
}

@keyframes progress {
    0% { stroke-dasharray: 0 100; }
}

/* KPI Cards */
.sw-kpi-card {
    display: flex;
    align-items: center;
    gap: 1rem;
    padding: 0.75rem;
    background: var(--sw-bg-secondary);
    border-radius: 10px;
    height: 100%;
}

.kpi-icon {
    width: 48px;
    height: 48px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.25rem;
}

.kpi-value {
    font-size: 1.5rem;
    font-weight: 700;
    line-height: 1.2;
}

.kpi-label {
    font-size: 0.75rem;
    color: var(--sw-text-secondary);
}

/* Metric Items */
.metric-item {
    padding: 0.5rem 0;
}

.metric-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 0.5rem;
}

.metric-label {
    font-size: 0.75rem;
    color: var(--sw-text-secondary);
}

.metric-value-sm {
    font-weight: 600;
}

.metric-value-lg {
    font-size: 1.25rem;
    font-weight: 600;
}

/* Recommendation List */
.recommendation-list {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
}

.recommendation-item {
    padding: 0.75rem 1rem;
    background: var(--sw-bg-secondary);
    border-radius: 8px;
    border-left: 3px solid var(--sw-border);
}

.recommendation-item.priority-critical { border-left-color: var(--sw-danger); }
.recommendation-item.priority-high { border-left-color: var(--sw-warning); }
.recommendation-item.priority-medium { border-left-color: var(--sw-info); }
.recommendation-item.priority-low { border-left-color: var(--sw-text-secondary); }

.rec-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 0.25rem;
}

.rec-desc {
    font-size: 0.875rem;
    color: var(--sw-text-secondary);
    margin-top: 0.5rem;
}

/* Top Talker Cards */
.top-talker-card {
    background: var(--sw-bg-secondary);
    padding: 1rem;
    border-radius: 10px;
    height: 100%;
}

.top-talker-card .rank {
    font-weight: 700;
    color: var(--sw-primary);
}

.top-talker-card .device-name {
    font-weight: 500;
    text-decoration: none;
    color: #ffffff !important;
}

.top-talker-card .device-name:hover,
.top-talker-card .device-name:visited,
.top-talker-card .device-name:active,
.top-talker-card .device-name:focus {
    color: #ffffff !important;
    text-decoration: underline;
}

.top-talker-card .traffic-value {
    font-size: 1.25rem;
    font-weight: 600;
    margin-bottom: 0.5rem;
    color: #ffffff !important;
}

/* Print Styles */
@media print {
    .navbar, .btn-group, select, .card-header {
        -webkit-print-color-adjust: exact;
        print-color-adjust: exact;
    }
}
</style>

<script>
document.addEventListener('DOMContentLoaded', function() {
    // Chart.js dark theme defaults
    Chart.defaults.color = '#e2e8f0';
    Chart.defaults.borderColor = 'rgba(255, 255, 255, 0.1)';

    // Alert Trend Chart
    const alertTrendCtx = document.getElementById('alertTrendChart');
    if (alertTrendCtx) {
        new Chart(alertTrendCtx.getContext('2d'), {
            type: 'bar',
            data: {
                labels: <?= json_encode(array_column($alertTrend, 'date')) ?>,
                datasets: [
                    {
                        label: 'Critical',
                        data: <?= json_encode(array_map('intval', array_column($alertTrend, 'critical'))) ?>,
                        backgroundColor: '#ef4444'
                    },
                    {
                        label: 'High',
                        data: <?= json_encode(array_map('intval', array_column($alertTrend, 'high'))) ?>,
                        backgroundColor: '#f59e0b'
                    },
                    {
                        label: 'Medium',
                        data: <?= json_encode(array_map('intval', array_column($alertTrend, 'medium'))) ?>,
                        backgroundColor: '#3b82f6'
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { stacked: true, grid: { display: false } },
                    y: { stacked: true, beginAtZero: true, grid: { color: 'rgba(255,255,255,0.05)' } }
                },
                plugins: {
                    legend: { position: 'top', labels: { usePointStyle: true, boxWidth: 8 } }
                }
            }
        });
    }

    // Alert Distribution Chart
    const alertDistCtx = document.getElementById('alertDistChart');
    if (alertDistCtx) {
        new Chart(alertDistCtx.getContext('2d'), {
            type: 'doughnut',
            data: {
                labels: ['Critical', 'High', 'Medium', 'Low'],
                datasets: [{
                    data: [
                        <?= $alerts['critical'] ?? 0 ?>,
                        <?= $alerts['high'] ?? 0 ?>,
                        <?= $alerts['medium'] ?? 0 ?>,
                        <?= $alerts['low'] ?? 0 ?>
                    ],
                    backgroundColor: ['#ef4444', '#f59e0b', '#3b82f6', '#6b7280'],
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '65%',
                plugins: {
                    legend: { position: 'bottom', labels: { usePointStyle: true, padding: 12, boxWidth: 8 } }
                }
            }
        });
    }

    // Performance Trend Chart
    const perfCtx = document.getElementById('perfTrendChart');
    if (perfCtx) {
        new Chart(perfCtx.getContext('2d'), {
            type: 'line',
            data: {
                labels: <?= json_encode(array_column($perfTrend, 'date')) ?>,
                datasets: [
                    {
                        label: 'CPU %',
                        data: <?= json_encode(array_map(fn($v) => round($v, 1), array_column($perfTrend, 'avg_cpu'))) ?>,
                        borderColor: '#6366f1',
                        backgroundColor: 'rgba(99, 102, 241, 0.1)',
                        fill: true,
                        tension: 0.4
                    },
                    {
                        label: 'RAM %',
                        data: <?= json_encode(array_map(fn($v) => round($v, 1), array_column($perfTrend, 'avg_ram'))) ?>,
                        borderColor: '#22c55e',
                        backgroundColor: 'rgba(34, 197, 94, 0.1)',
                        fill: true,
                        tension: 0.4
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: { beginAtZero: true, max: 100, grid: { color: 'rgba(255,255,255,0.05)' } },
                    x: { grid: { display: false } }
                },
                plugins: {
                    legend: { position: 'top', labels: { usePointStyle: true, boxWidth: 8 } }
                }
            }
        });
    }

    // Traffic Chart
    const trafficCtx = document.getElementById('trafficChart');
    if (trafficCtx) {
        new Chart(trafficCtx.getContext('2d'), {
            type: 'line',
            data: {
                labels: <?= json_encode(array_column($trafficTrend, 'date')) ?>,
                datasets: [
                    {
                        label: 'Inbound',
                        data: <?= json_encode(array_map('intval', array_column($trafficTrend, 'traffic_in'))) ?>,
                        borderColor: '#22c55e',
                        backgroundColor: 'rgba(34, 197, 94, 0.1)',
                        fill: true,
                        tension: 0.4
                    },
                    {
                        label: 'Outbound',
                        data: <?= json_encode(array_map('intval', array_column($trafficTrend, 'traffic_out'))) ?>,
                        borderColor: '#3b82f6',
                        backgroundColor: 'rgba(59, 130, 246, 0.1)',
                        fill: true,
                        tension: 0.4
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: true,
                        grid: { color: 'rgba(255,255,255,0.05)' },
                        ticks: { callback: formatBytes }
                    },
                    x: { grid: { display: false } }
                },
                plugins: {
                    legend: { position: 'top', labels: { usePointStyle: true, boxWidth: 8 } },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return context.dataset.label + ': ' + formatBytes(context.raw);
                            }
                        }
                    }
                }
            }
        });
    }
});

function formatBytes(bytes) {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

function exportReport(format) {
    const data = {
        generated_at: new Date().toISOString(),
        period_days: <?= $selectedPeriod ?>,
        health_score: <?= $healthScore ?>,
        availability: <?= round($availability, 2) ?>,
        resolution_rate: <?= $resolutionRate ?>,
        devices: <?= json_encode($devices) ?>,
        alerts: <?= json_encode($alerts) ?>,
        metrics: <?= json_encode($metrics) ?>,
        syslog: <?= json_encode($syslogStats) ?>
    };

    if (format === 'json') {
        const blob = new Blob([JSON.stringify(data, null, 2)], {type: 'application/json'});
        downloadBlob(blob, `swatchmonitor_report_${Date.now()}.json`);
    } else if (format === 'csv') {
        let csv = 'SwatchMonitor Network Report\n';
        csv += `Generated,${data.generated_at}\n`;
        csv += `Period,${data.period_days} days\n\n`;
        csv += 'Metric,Value\n';
        csv += `Health Score,${data.health_score}\n`;
        csv += `Availability,${data.availability}%\n`;
        csv += `Resolution Rate,${data.resolution_rate}%\n`;
        csv += `Total Devices,${data.devices.total}\n`;
        csv += `Online Devices,${data.devices.online}\n`;
        csv += `Offline Devices,${data.devices.offline}\n`;
        csv += `Total Alerts,${data.alerts.total}\n`;
        csv += `Critical Alerts,${data.alerts.critical}\n`;
        csv += `High Alerts,${data.alerts.high}\n`;
        csv += `Open Alerts,${data.alerts.open_alerts}\n`;
        csv += `Avg CPU,${parseFloat(data.metrics.avg_cpu || 0).toFixed(1)}%\n`;
        csv += `Max CPU,${parseFloat(data.metrics.max_cpu || 0).toFixed(1)}%\n`;
        csv += `Avg RAM,${parseFloat(data.metrics.avg_ram || 0).toFixed(1)}%\n`;
        csv += `Traffic In,${data.metrics.total_traffic_in}\n`;
        csv += `Traffic Out,${data.metrics.total_traffic_out}\n`;

        const blob = new Blob([csv], {type: 'text/csv'});
        downloadBlob(blob, `swatchmonitor_report_${Date.now()}.csv`);
    }
}

function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}
</script>

<?php renderFooter(); ?>
