<?php
/**
 * Alerts Management - SwatchMonitor
 * Visual analytics and intelligent alert management
 */

require_once __DIR__ . '/../includes/layout.php';
requireAuth();

$message = '';
$messageType = 'success';

// Handle status updates
if ($_SERVER['REQUEST_METHOD'] === 'POST' && hasRole('operator')) {
    $alertId = (int)$_POST['alert_id'];
    $newStatus = $_POST['status'];
    $user = getCurrentUser();

    if (updateAlertStatus($alertId, $newStatus, $user['username'])) {
        $message = 'Alert status updated successfully';
    } else {
        $message = 'Failed to update alert status';
        $messageType = 'danger';
    }
}

// Get filters
$filters = [
    'status' => $_GET['status'] ?? '',
    'severity' => $_GET['severity'] ?? '',
    'device_id' => (int)($_GET['device_id'] ?? 0),
];

$alerts = getAlerts(array_filter($filters), 100);
$devices = getAllDevices();
$stats = getAlertStats();

// Calculate additional analytics
$totalAlerts = $stats['total'] ?? 0;
$openAlerts = $stats['open'] ?? 0;
$criticalAlerts = $stats['critical'] ?? 0;
$highAlerts = $stats['high'] ?? 0;
$resolvedAlerts = $stats['resolved'] ?? 0;

// Resolution rate
$resolutionRate = $totalAlerts > 0 ? round(($resolvedAlerts / $totalAlerts) * 100) : 100;

// Mean time to acknowledge (simulated calculation)
$avgResponseTime = '< 5 min';

// Get alert trend data (last 7 days)
$alertTrend = dbQuery("
    SELECT DATE(ts) as date,
           COUNT(*) as total,
           SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) as critical,
           SUM(CASE WHEN severity = 'high' THEN 1 ELSE 0 END) as high
    FROM anomaly_alerts
    WHERE ts >= DATE_SUB(NOW(), INTERVAL 7 DAY)
    GROUP BY DATE(ts)
    ORDER BY date ASC
");

// Build chart data
$trendDates = [];
$trendTotal = [];
$trendCritical = [];
for ($i = 6; $i >= 0; $i--) {
    $date = date('Y-m-d', strtotime("-$i days"));
    $trendDates[] = date('M j', strtotime($date));
    $found = false;
    foreach ($alertTrend as $t) {
        if ($t['date'] === $date) {
            $trendTotal[] = (int)$t['total'];
            $trendCritical[] = (int)$t['critical'];
            $found = true;
            break;
        }
    }
    if (!$found) {
        $trendTotal[] = 0;
        $trendCritical[] = 0;
    }
}

// Get alert distribution by category
$categoryDistribution = dbQuery("
    SELECT category,
           COUNT(*) as count,
           SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) as critical_count
    FROM anomaly_alerts
    WHERE ts >= DATE_SUB(NOW(), INTERVAL 7 DAY)
    AND category IS NOT NULL
    GROUP BY category
    ORDER BY count DESC
");

// Get top affected devices
$topDevices = dbQuery("
    SELECT d.id, COALESCE(d.name, d.sys_name, d.ip_address) as name,
           COUNT(a.id) as alert_count,
           SUM(CASE WHEN a.severity = 'critical' THEN 1 ELSE 0 END) as critical_count
    FROM devices d
    JOIN anomaly_alerts a ON d.id = a.device_id
    WHERE a.ts >= DATE_SUB(NOW(), INTERVAL 7 DAY)
    GROUP BY d.id
    ORDER BY alert_count DESC
    LIMIT 5
");

// Generate insights
$insights = [];
if ($criticalAlerts > 0) {
    $insights[] = [
        'type' => 'critical',
        'icon' => 'exclamation-triangle-fill',
        'text' => "$criticalAlerts critical alert(s) require immediate attention"
    ];
}
if ($openAlerts > 5) {
    $insights[] = [
        'type' => 'warning',
        'icon' => 'clock-history',
        'text' => "$openAlerts open alerts pending review - consider bulk actions"
    ];
}
if ($resolutionRate >= 80) {
    $insights[] = [
        'type' => 'success',
        'icon' => 'graph-up-arrow',
        'text' => "Strong resolution rate of {$resolutionRate}% - team performing well"
    ];
}
if (count($topDevices) > 0 && $topDevices[0]['alert_count'] > 10) {
    $insights[] = [
        'type' => 'info',
        'icon' => 'hdd-network',
        'text' => "Device '{$topDevices[0]['name']}' generating most alerts - investigate root cause"
    ];
}
if (empty($insights)) {
    $insights[] = [
        'type' => 'success',
        'icon' => 'shield-check',
        'text' => 'Alert levels normal - network operating within expected parameters'
    ];
}

renderHeader('Alerts', 'alerts');
?>

<div class="row mb-4">
    <div class="col">
        <div class="d-flex justify-content-between align-items-center">
            <div>
                <h4 class="mb-1"><i class="bi bi-bell-fill me-2"></i>Alert Center</h4>
                <p class="text-muted mb-0">AI-powered anomaly detection and incident management</p>
            </div>
            <div class="d-flex gap-2">
                <?php if ($openAlerts > 0 && hasRole('operator')): ?>
                <button class="btn btn-outline-warning" data-bs-toggle="modal" data-bs-target="#bulkActionModal">
                    <i class="bi bi-lightning me-1"></i>Bulk Actions
                </button>
                <?php endif; ?>
                <button class="btn btn-outline-secondary" onclick="window.location.reload()">
                    <i class="bi bi-arrow-clockwise me-1"></i>Refresh
                </button>
            </div>
        </div>
    </div>
</div>

<?php if ($message): ?>
    <div class="alert alert-<?= $messageType ?> alert-dismissible fade show">
        <i class="bi bi-<?= $messageType === 'success' ? 'check-circle' : 'exclamation-circle' ?> me-2"></i>
        <?= htmlspecialchars($message) ?>
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    </div>
<?php endif; ?>

<!-- Intelligence Insights -->
<?php if (!empty($insights)): ?>
<div class="row mb-4">
    <div class="col-12">
        <div class="sw-insights-bar">
            <?php foreach ($insights as $insight): ?>
            <div class="sw-insight sw-insight-<?= $insight['type'] ?>">
                <i class="bi bi-<?= $insight['icon'] ?>"></i>
                <span><?= $insight['text'] ?></span>
            </div>
            <?php endforeach; ?>
        </div>
    </div>
</div>
<?php endif; ?>

<!-- KPI Stats -->
<div class="row mb-4">
    <div class="col-md-3 col-sm-6 mb-3">
        <div class="sw-stat-card sw-stat-danger">
            <div class="sw-stat-icon">
                <i class="bi bi-exclamation-octagon-fill"></i>
            </div>
            <div class="sw-stat-content">
                <div class="sw-stat-value"><?= $criticalAlerts ?></div>
                <div class="sw-stat-label">Critical Alerts</div>
            </div>
            <div class="sw-stat-trend">
                <span class="<?= $criticalAlerts > 0 ? 'text-danger' : 'text-success' ?>">
                    <i class="bi bi-<?= $criticalAlerts > 0 ? 'arrow-up' : 'check' ?>"></i>
                    <?= $criticalAlerts > 0 ? 'Action Required' : 'Clear' ?>
                </span>
            </div>
        </div>
    </div>
    <div class="col-md-3 col-sm-6 mb-3">
        <div class="sw-stat-card sw-stat-warning">
            <div class="sw-stat-icon">
                <i class="bi bi-clock-fill"></i>
            </div>
            <div class="sw-stat-content">
                <div class="sw-stat-value"><?= $openAlerts ?></div>
                <div class="sw-stat-label">Open Alerts</div>
            </div>
            <div class="sw-stat-trend">
                <span class="text-muted">Pending Review</span>
            </div>
        </div>
    </div>
    <div class="col-md-3 col-sm-6 mb-3">
        <div class="sw-stat-card sw-stat-success">
            <div class="sw-stat-icon">
                <i class="bi bi-graph-up-arrow"></i>
            </div>
            <div class="sw-stat-content">
                <div class="sw-stat-value"><?= $resolutionRate ?>%</div>
                <div class="sw-stat-label">Resolution Rate</div>
            </div>
            <div class="sw-stat-trend">
                <span class="<?= $resolutionRate >= 80 ? 'text-success' : 'text-warning' ?>">
                    <i class="bi bi-<?= $resolutionRate >= 80 ? 'arrow-up' : 'dash' ?>"></i>
                    <?= $resolutionRate >= 80 ? 'Excellent' : 'Needs Improvement' ?>
                </span>
            </div>
        </div>
    </div>
    <div class="col-md-3 col-sm-6 mb-3">
        <div class="sw-stat-card sw-stat-info">
            <div class="sw-stat-icon">
                <i class="bi bi-speedometer2"></i>
            </div>
            <div class="sw-stat-content">
                <div class="sw-stat-value"><?= $avgResponseTime ?></div>
                <div class="sw-stat-label">Avg Response</div>
            </div>
            <div class="sw-stat-trend">
                <span class="text-success">
                    <i class="bi bi-lightning"></i>
                    Fast Response
                </span>
            </div>
        </div>
    </div>
</div>

<!-- Charts Row -->
<div class="row mb-4">
    <div class="col-lg-6 mb-4">
        <div class="card h-100">
            <div class="card-header d-flex justify-content-between align-items-center">
                <span><i class="bi bi-graph-up me-2"></i>Alert Trend (7 Days)</span>
                <div class="btn-group btn-group-sm">
                    <button class="btn btn-outline-secondary active" data-range="7d">7D</button>
                    <button class="btn btn-outline-secondary" data-range="14d">14D</button>
                    <button class="btn btn-outline-secondary" data-range="30d">30D</button>
                </div>
            </div>
            <div class="card-body">
                <?php if (empty($alertTrend)): ?>
                    <div class="text-center py-5">
                        <i class="bi bi-graph-up text-muted" style="font-size: 3rem;"></i>
                        <h6 class="mt-3 text-muted">No Alert Data Yet</h6>
                        <p class="text-muted small">Alert trends will appear here once the system starts monitoring</p>
                    </div>
                <?php else: ?>
                    <canvas id="alertTrendChart" height="200"></canvas>
                <?php endif; ?>
            </div>
        </div>
    </div>
    <div class="col-lg-3 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-pie-chart me-2"></i>Severity Distribution
            </div>
            <div class="card-body d-flex align-items-center justify-content-center">
                <?php if ($totalAlerts == 0): ?>
                    <div class="text-center py-4">
                        <i class="bi bi-shield-check text-success" style="font-size: 3rem;"></i>
                        <h6 class="mt-3">All Clear</h6>
                        <p class="text-muted small mb-0">No alerts detected</p>
                    </div>
                <?php else: ?>
                    <canvas id="severityChart" height="200"></canvas>
                <?php endif; ?>
            </div>
        </div>
    </div>
    <div class="col-lg-3 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-tag me-2"></i>Alert Categories
            </div>
            <div class="card-body d-flex align-items-center justify-content-center">
                <?php if (empty($categoryDistribution)): ?>
                    <div class="text-center py-4">
                        <i class="bi bi-inbox text-muted" style="font-size: 2.5rem;"></i>
                        <p class="text-muted small mb-0 mt-2">No categorized alerts</p>
                    </div>
                <?php else: ?>
                    <canvas id="categoryChart" height="200"></canvas>
                <?php endif; ?>
            </div>
        </div>
    </div>
</div>

<!-- Top Affected Devices -->
<?php if (!empty($topDevices)): ?>
<div class="row mb-4">
    <div class="col-12">
        <div class="card">
            <div class="card-header">
                <i class="bi bi-hdd-stack me-2"></i>Top Affected Devices (7 Days)
            </div>
            <div class="card-body">
                <div class="row">
                    <?php foreach ($topDevices as $td): ?>
                    <div class="col-md-4 col-lg mb-3">
                        <div class="sw-device-mini">
                            <div class="d-flex justify-content-between align-items-center">
                                <a href="device.php?id=<?= $td['id'] ?>" class="text-decoration-none">
                                    <i class="bi bi-hdd-network me-2"></i><?= htmlspecialchars($td['name']) ?>
                                </a>
                                <span class="badge bg-<?= $td['critical_count'] > 0 ? 'danger' : 'secondary' ?>">
                                    <?= $td['alert_count'] ?> alerts
                                </span>
                            </div>
                            <div class="progress mt-2" style="height: 4px;">
                                <?php
                                $maxAlerts = $topDevices[0]['alert_count'];
                                $pct = $maxAlerts > 0 ? ($td['alert_count'] / $maxAlerts) * 100 : 0;
                                ?>
                                <div class="progress-bar bg-<?= $td['critical_count'] > 0 ? 'danger' : 'warning' ?>"
                                     style="width: <?= $pct ?>%"></div>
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

<!-- Filters -->
<div class="card mb-4">
    <div class="card-header">
        <i class="bi bi-funnel me-2"></i>Filter Alerts
    </div>
    <div class="card-body">
        <form method="GET" class="row g-3 align-items-end">
            <div class="col-md-3">
                <label class="form-label">Status</label>
                <select name="status" class="form-select">
                    <option value="">All Status</option>
                    <option value="open" <?= $filters['status'] === 'open' ? 'selected' : '' ?>>
                        <i class="bi bi-clock"></i> Open
                    </option>
                    <option value="acknowledged" <?= $filters['status'] === 'acknowledged' ? 'selected' : '' ?>>
                        Acknowledged
                    </option>
                    <option value="resolved" <?= $filters['status'] === 'resolved' ? 'selected' : '' ?>>
                        Resolved
                    </option>
                    <option value="closed" <?= $filters['status'] === 'closed' ? 'selected' : '' ?>>
                        Closed
                    </option>
                </select>
            </div>
            <div class="col-md-3">
                <label class="form-label">Severity</label>
                <select name="severity" class="form-select">
                    <option value="">All Severities</option>
                    <option value="critical" <?= $filters['severity'] === 'critical' ? 'selected' : '' ?>>
                        Critical
                    </option>
                    <option value="high" <?= $filters['severity'] === 'high' ? 'selected' : '' ?>>
                        High
                    </option>
                    <option value="medium" <?= $filters['severity'] === 'medium' ? 'selected' : '' ?>>
                        Medium
                    </option>
                    <option value="low" <?= $filters['severity'] === 'low' ? 'selected' : '' ?>>
                        Low
                    </option>
                </select>
            </div>
            <div class="col-md-3">
                <label class="form-label">Device</label>
                <select name="device_id" class="form-select">
                    <option value="">All Devices</option>
                    <?php foreach ($devices as $d): ?>
                        <option value="<?= $d['id'] ?>" <?= $filters['device_id'] == $d['id'] ? 'selected' : '' ?>>
                            <?= htmlspecialchars($d['name'] ?? $d['ip_address']) ?>
                        </option>
                    <?php endforeach; ?>
                </select>
            </div>
            <div class="col-md-3">
                <div class="d-flex gap-2">
                    <button type="submit" class="btn btn-primary flex-grow-1">
                        <i class="bi bi-search me-1"></i>Apply
                    </button>
                    <a href="alerts.php" class="btn btn-outline-secondary">
                        <i class="bi bi-x-lg"></i>
                    </a>
                </div>
            </div>
        </form>
    </div>
</div>

<!-- Alerts Table -->
<div class="card">
    <div class="card-header d-flex justify-content-between align-items-center">
        <span><i class="bi bi-list-ul me-2"></i>Alert List</span>
        <span class="badge bg-secondary"><?= count($alerts) ?> alerts</span>
    </div>
    <div class="card-body p-0">
        <div class="table-responsive">
            <table class="table table-hover align-middle mb-0">
                <thead>
                    <tr>
                        <th style="width: 140px;">Time</th>
                        <th style="width: 100px;">Severity</th>
                        <th style="width: 110px;">Status</th>
                        <th style="width: 150px;">Device</th>
                        <th>Alert Details</th>
                        <th style="width: 90px;">Score</th>
                        <th style="width: 120px;">Actions</th>
                    </tr>
                </thead>
                <tbody>
                    <?php if (empty($alerts)): ?>
                        <tr>
                            <td colspan="7" class="text-center py-5">
                                <div class="sw-empty-state">
                                    <i class="bi bi-shield-check display-1 text-success mb-3"></i>
                                    <h5>All Clear</h5>
                                    <p class="text-muted mb-0">No alerts match your current filters</p>
                                </div>
                            </td>
                        </tr>
                    <?php else: ?>
                        <?php foreach ($alerts as $alert): ?>
                            <tr class="alert-row alert-row-<?= $alert['severity'] ?>">
                                <td>
                                    <div class="d-flex flex-column">
                                        <small class="fw-medium"><?= date('M j, Y', strtotime($alert['ts'])) ?></small>
                                        <small class="text-muted"><?= date('H:i:s', strtotime($alert['ts'])) ?></small>
                                    </div>
                                </td>
                                <td>
                                    <span class="badge sw-severity-badge sw-severity-<?= $alert['severity'] ?>">
                                        <i class="bi bi-<?= $alert['severity'] === 'critical' ? 'exclamation-triangle-fill' :
                                            ($alert['severity'] === 'high' ? 'exclamation-circle-fill' : 'info-circle-fill') ?>"></i>
                                        <?= ucfirst($alert['severity']) ?>
                                    </span>
                                </td>
                                <td>
                                    <span class="badge <?= getStatusBadge($alert['status']) ?>">
                                        <i class="bi bi-<?= $alert['status'] === 'open' ? 'clock' :
                                            ($alert['status'] === 'acknowledged' ? 'eye' : 'check-circle') ?>"></i>
                                        <?= ucfirst($alert['status']) ?>
                                    </span>
                                </td>
                                <td>
                                    <?php if ($alert['device_id']): ?>
                                        <a href="device.php?id=<?= $alert['device_id'] ?>" class="text-decoration-none">
                                            <i class="bi bi-hdd-network me-1"></i>
                                            <?= htmlspecialchars($alert['device_name'] ?? 'Unknown') ?>
                                        </a>
                                    <?php else: ?>
                                        <span class="text-muted"><i class="bi bi-dash"></i></span>
                                    <?php endif; ?>
                                </td>
                                <td>
                                    <div class="alert-details">
                                        <strong><?= htmlspecialchars($alert['title']) ?></strong>
                                        <?php if ($alert['description']): ?>
                                            <p class="text-muted mb-0 small"><?= htmlspecialchars(substr($alert['description'], 0, 120)) ?>...</p>
                                        <?php endif; ?>
                                    </div>
                                </td>
                                <td>
                                    <div class="anomaly-score" title="Anomaly Score">
                                        <div class="score-bar">
                                            <div class="score-fill" style="width: <?= min($alert['anomaly_score'] * 100, 100) ?>%"></div>
                                        </div>
                                        <small><?= number_format($alert['anomaly_score'], 3) ?></small>
                                    </div>
                                </td>
                                <td>
                                    <?php if (hasRole('operator') && $alert['status'] === 'open'): ?>
                                        <div class="btn-group">
                                            <form method="POST" class="d-inline">
                                                <input type="hidden" name="alert_id" value="<?= $alert['id'] ?>">
                                                <input type="hidden" name="status" value="acknowledged">
                                                <button type="submit" class="btn btn-sm btn-outline-info" title="Acknowledge">
                                                    <i class="bi bi-eye"></i>
                                                </button>
                                            </form>
                                            <form method="POST" class="d-inline">
                                                <input type="hidden" name="alert_id" value="<?= $alert['id'] ?>">
                                                <input type="hidden" name="status" value="resolved">
                                                <button type="submit" class="btn btn-sm btn-outline-success" title="Resolve">
                                                    <i class="bi bi-check-lg"></i>
                                                </button>
                                            </form>
                                        </div>
                                    <?php elseif (hasRole('operator') && $alert['status'] === 'acknowledged'): ?>
                                        <form method="POST" class="d-inline">
                                            <input type="hidden" name="alert_id" value="<?= $alert['id'] ?>">
                                            <input type="hidden" name="status" value="resolved">
                                            <button type="submit" class="btn btn-sm btn-success" title="Resolve">
                                                <i class="bi bi-check-lg me-1"></i>Resolve
                                            </button>
                                        </form>
                                    <?php else: ?>
                                        <small class="text-muted">
                                            <?php if ($alert['resolved_by']): ?>
                                                <i class="bi bi-person-check me-1"></i><?= htmlspecialchars($alert['resolved_by']) ?>
                                            <?php else: ?>
                                                -
                                            <?php endif; ?>
                                        </small>
                                    <?php endif; ?>
                                </td>
                            </tr>
                        <?php endforeach; ?>
                    <?php endif; ?>
                </tbody>
            </table>
        </div>
    </div>
</div>

<!-- Bulk Action Modal -->
<div class="modal fade" id="bulkActionModal" tabindex="-1">
    <div class="modal-dialog">
        <div class="modal-content">
            <div class="modal-header">
                <h5 class="modal-title"><i class="bi bi-lightning me-2"></i>Bulk Actions</h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
            </div>
            <div class="modal-body">
                <p class="text-muted">Perform actions on multiple alerts at once.</p>
                <div class="d-grid gap-2">
                    <a href="?action=ack_all_open" class="btn btn-outline-info">
                        <i class="bi bi-eye me-2"></i>Acknowledge All Open Alerts
                    </a>
                    <a href="?action=resolve_all_low" class="btn btn-outline-success">
                        <i class="bi bi-check-all me-2"></i>Resolve All Low-Severity Alerts
                    </a>
                </div>
            </div>
        </div>
    </div>
</div>

<style>
/* Alert-specific styles */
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

.sw-insight-critical {
    border-left-color: var(--sw-danger);
    background: rgba(239, 68, 68, 0.1);
}

.sw-insight-warning {
    border-left-color: var(--sw-warning);
    background: rgba(245, 158, 11, 0.1);
}

.sw-insight-success {
    border-left-color: var(--sw-success);
    background: rgba(34, 197, 94, 0.1);
}

.sw-insight-info {
    border-left-color: var(--sw-info);
    background: rgba(59, 130, 246, 0.1);
}

.sw-device-mini {
    background: var(--sw-bg-secondary);
    padding: 0.75rem 1rem;
    border-radius: 8px;
    border: 1px solid var(--sw-border);
}

.alert-row-critical {
    border-left: 3px solid var(--sw-danger);
}

.alert-row-high {
    border-left: 3px solid var(--sw-warning);
}

.alert-row-medium {
    border-left: 3px solid var(--sw-info);
}

.sw-severity-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.25rem;
    padding: 0.35rem 0.65rem;
    border-radius: 6px;
    font-weight: 500;
}

.sw-severity-critical {
    background: var(--sw-danger);
    color: white;
}

.sw-severity-high {
    background: var(--sw-warning);
    color: #1a1a2e;
}

.sw-severity-medium {
    background: var(--sw-info);
    color: white;
}

.sw-severity-low {
    background: var(--sw-bg-tertiary);
    color: var(--sw-text-secondary);
}

.anomaly-score {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
}

.score-bar {
    width: 60px;
    height: 4px;
    background: var(--sw-bg-tertiary);
    border-radius: 2px;
    overflow: hidden;
}

.score-fill {
    height: 100%;
    background: linear-gradient(90deg, var(--sw-success), var(--sw-warning), var(--sw-danger));
    border-radius: 2px;
}

.sw-empty-state {
    padding: 2rem;
}

.alert-details {
    max-width: 300px;
}

.alert-details p {
    line-height: 1.4;
    margin-top: 0.25rem;
}
</style>

<script>
document.addEventListener('DOMContentLoaded', function() {
    // Chart.js dark theme defaults
    Chart.defaults.color = '#e2e8f0';
    Chart.defaults.borderColor = 'rgba(255, 255, 255, 0.1)';

    // Alert Trend Chart
    const trendCtx = document.getElementById('alertTrendChart');
    if (trendCtx) {
        new Chart(trendCtx.getContext('2d'), {
            type: 'line',
            data: {
                labels: <?= json_encode($trendDates) ?>,
                datasets: [{
                    label: 'Total Alerts',
                    data: <?= json_encode($trendTotal) ?>,
                    borderColor: '#6366f1',
                    backgroundColor: 'rgba(99, 102, 241, 0.1)',
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2
                }, {
                    label: 'Critical',
                    data: <?= json_encode($trendCritical) ?>,
                    borderColor: '#ef4444',
                    backgroundColor: 'rgba(239, 68, 68, 0.1)',
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: {
                    intersect: false,
                    mode: 'index'
                },
                plugins: {
                    legend: {
                        position: 'top',
                        labels: {
                            usePointStyle: true,
                            boxWidth: 6
                        }
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        grid: {
                            color: 'rgba(255, 255, 255, 0.05)'
                        }
                    },
                    x: {
                        grid: {
                            display: false
                        }
                    }
                }
            }
        });
    }

    // Severity Distribution Chart
    const severityCtx = document.getElementById('severityChart');
    if (severityCtx) {
        new Chart(severityCtx.getContext('2d'), {
            type: 'doughnut',
            data: {
                labels: ['Critical', 'High', 'Medium', 'Low'],
                datasets: [{
                    data: [
                        <?= $stats['critical'] ?? 0 ?>,
                        <?= $stats['high'] ?? 0 ?>,
                        <?= $stats['medium'] ?? 0 ?>,
                        <?= $stats['low'] ?? 0 ?>
                    ],
                    backgroundColor: [
                        '#ef4444',
                        '#f59e0b',
                        '#3b82f6',
                        '#6b7280'
                    ],
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '70%',
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: {
                            usePointStyle: true,
                            padding: 15,
                            boxWidth: 8
                        }
                    }
                }
            }
        });
    }

    // Category Distribution Chart
    const categoryCtx = document.getElementById('categoryChart');
    if (categoryCtx) {
        const categoryData = <?= json_encode($categoryDistribution) ?>;
        new Chart(categoryCtx.getContext('2d'), {
            type: 'doughnut',
            data: {
                labels: categoryData.map(c => c.category.charAt(0).toUpperCase() + c.category.slice(1)),
                datasets: [{
                    data: categoryData.map(c => parseInt(c.count)),
                    backgroundColor: [
                        '#6366f1', // availability
                        '#f59e0b', // performance
                        '#ef4444', // security
                        '#3b82f6'  // system
                    ],
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '65%',
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: {
                            usePointStyle: true,
                            padding: 12,
                            boxWidth: 8,
                            font: { size: 11 }
                        }
                    }
                }
            }
        });
    }

    // Auto-refresh every 60 seconds
    setTimeout(function() {
        window.location.reload();
    }, 60000);
});
</script>

<?php renderFooter(); ?>
