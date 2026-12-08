<?php
/**
 * Device Detail Page
 */

require_once __DIR__ . '/../includes/layout.php';
requireAuth();

$deviceId = (int)($_GET['id'] ?? 0);
$device = getDeviceById($deviceId);

if (!$device) {
    header('Location: devices.php');
    exit;
}

// Get device data
$metrics = getLatestMetrics($deviceId, 60);
$alerts = getAlerts(['device_id' => $deviceId], 10);
$syslogs = getSyslogEvents(['device_id' => $deviceId], 20);
$trafficData = getTrafficChartData($deviceId, '1 HOUR');

// Get latest metrics for display
$latestMetric = $metrics[0] ?? null;

// Device name with fallback
$deviceName = $device['name'] ?: $device['sys_name'] ?: $device['ip_address'];

// Get MAC address and vendor info from discovery
$discoveryInfo = dbQueryOne("
    SELECT sys_descr FROM devices WHERE id = ?
", [$deviceId]);
$macAddress = null;
$vendor = null;
if ($discoveryInfo && $discoveryInfo['sys_descr']) {
    // sys_descr contains vendor info from discovery
    $vendor = $discoveryInfo['sys_descr'];
}

// Determine if this is the host PC
$isHostPC = strpos($deviceName, 'Host PC') !== false ||
            strpos($deviceName, 'Astra') !== false ||
            $device['device_type'] === 'workstation';

// Check data availability
$hasCpuData = $latestMetric && $latestMetric['cpu_usage'] > 0;
$hasRamData = $latestMetric && $latestMetric['ram_usage'] > 0;
$hasTrafficData = !empty($trafficData) && array_sum(array_column($trafficData, 'bytes_in')) > 0;
$hasMetricsHistory = count($metrics) > 5;

// Calculate uptime if available
$uptimeText = 'N/A';
if ($latestMetric && $latestMetric['uptime'] > 0) {
    $days = floor($latestMetric['uptime'] / 86400);
    $hours = floor(($latestMetric['uptime'] % 86400) / 3600);
    $minutes = floor(($latestMetric['uptime'] % 3600) / 60);
    $uptimeText = "${days}d ${hours}h ${minutes}m";
}

renderHeader($deviceName, 'devices');
?>

<div class="row mb-4">
    <div class="col">
        <nav aria-label="breadcrumb">
            <ol class="breadcrumb mb-2">
                <li class="breadcrumb-item"><a href="devices.php">Devices</a></li>
                <li class="breadcrumb-item active"><?= htmlspecialchars($deviceName) ?></li>
            </ol>
        </nav>
        <h4>
            <i class="bi bi-router me-2"></i><?= htmlspecialchars($deviceName) ?>
            <span class="badge <?= getStatusBadge($device['status']) ?> ms-2">
                <?= ucfirst($device['status']) ?>
            </span>
        </h4>
    </div>
</div>

<!-- Device Info Cards -->
<div class="row mb-4">
    <div class="col-xl-3 col-md-6 mb-3">
        <div class="card h-100">
            <div class="card-body">
                <h6 class="text-muted mb-2">IP Address</h6>
                <h4 class="mb-0"><code><?= htmlspecialchars($device['ip_address']) ?></code></h4>
                <?php if ($vendor): ?>
                    <small class="text-muted"><i class="bi bi-building"></i> <?= htmlspecialchars($vendor) ?></small>
                <?php endif; ?>
            </div>
        </div>
    </div>
    <div class="col-xl-3 col-md-6 mb-3">
        <div class="card h-100">
            <div class="card-body">
                <h6 class="text-muted mb-2">CPU Usage</h6>
                <?php if ($hasCpuData): ?>
                    <h4 class="mb-0"><?= number_format($latestMetric['cpu_usage'], 1) ?>%</h4>
                    <?php if ($latestMetric['cpu_usage'] > 80): ?>
                        <small class="text-danger"><i class="bi bi-exclamation-triangle"></i> High</small>
                    <?php elseif ($latestMetric['cpu_usage'] > 60): ?>
                        <small class="text-warning"><i class="bi bi-exclamation-circle"></i> Moderate</small>
                    <?php else: ?>
                        <small class="text-success"><i class="bi bi-check-circle"></i> Normal</small>
                    <?php endif; ?>
                <?php else: ?>
                    <h4 class="mb-0 text-muted">N/A</h4>
                    <small class="text-muted">
                        <?= $isHostPC ? '<i class="bi bi-hourglass"></i> Collecting...' : '<i class="bi bi-info-circle"></i> SNMP required' ?>
                    </small>
                <?php endif; ?>
            </div>
        </div>
    </div>
    <div class="col-xl-3 col-md-6 mb-3">
        <div class="card h-100">
            <div class="card-body">
                <h6 class="text-muted mb-2">Memory Usage</h6>
                <?php if ($hasRamData): ?>
                    <h4 class="mb-0"><?= number_format($latestMetric['ram_usage'], 1) ?>%</h4>
                    <?php if ($latestMetric['ram_usage'] > 90): ?>
                        <small class="text-danger"><i class="bi bi-exclamation-triangle"></i> High</small>
                    <?php elseif ($latestMetric['ram_usage'] > 75): ?>
                        <small class="text-warning"><i class="bi bi-exclamation-circle"></i> Moderate</small>
                    <?php else: ?>
                        <small class="text-success"><i class="bi bi-check-circle"></i> Normal</small>
                    <?php endif; ?>
                <?php else: ?>
                    <h4 class="mb-0 text-muted">N/A</h4>
                    <small class="text-muted">
                        <?= $isHostPC ? '<i class="bi bi-hourglass"></i> Collecting...' : '<i class="bi bi-info-circle"></i> SNMP required' ?>
                    </small>
                <?php endif; ?>
            </div>
        </div>
    </div>
    <div class="col-xl-3 col-md-6 mb-3">
        <div class="card h-100">
            <div class="card-body">
                <h6 class="text-muted mb-2">Uptime</h6>
                <h4 class="mb-0"><?= $uptimeText ?></h4>
                <small class="text-muted"><i class="bi bi-clock"></i> Last seen: <?= timeAgo($device['last_seen']) ?></small>
            </div>
        </div>
    </div>
</div>

<!-- Charts Row -->
<div class="row mb-4">
    <div class="col-xl-8 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-graph-up me-2"></i>Network Traffic (Last Hour)
            </div>
            <div class="card-body">
                <?php if ($hasTrafficData): ?>
                    <canvas id="trafficChart" height="100"></canvas>
                <?php else: ?>
                    <div class="text-center py-5">
                        <i class="bi bi-info-circle" style="font-size: 3rem; color: var(--sw-text-muted);"></i>
                        <h5 class="mt-3 mb-2">No Traffic Data Available</h5>
                        <p class="text-muted mb-3">Traffic monitoring requires one of the following:</p>
                        <ul class="list-unstyled text-muted">
                            <li><i class="bi bi-check"></i> NetFlow v5/v9 configured on device</li>
                            <li><i class="bi bi-check"></i> SNMP interface counters enabled</li>
                            <li><i class="bi bi-check"></i> Packet capture on host (advanced)</li>
                        </ul>
                        <?php if ($isHostPC): ?>
                            <div class="alert alert-info mt-3" style="max-width: 500px; margin: 0 auto;">
                                <i class="bi bi-hourglass-split"></i> Traffic data is being collected. Check back in a few minutes.
                            </div>
                        <?php endif; ?>
                    </div>
                <?php endif; ?>
            </div>
        </div>
    </div>
    <div class="col-xl-4 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-cpu me-2"></i>Resource Usage
            </div>
            <div class="card-body d-flex justify-content-center align-items-center">
                <?php if ($hasCpuData || $hasRamData): ?>
                    <div style="max-width: 250px; max-height: 250px;">
                        <canvas id="resourceChart"></canvas>
                    </div>
                <?php else: ?>
                    <div class="text-center">
                        <i class="bi bi-cpu" style="font-size: 3rem; color: var(--sw-text-muted);"></i>
                        <h6 class="mt-3 mb-2">Resource Monitoring Unavailable</h6>
                        <p class="text-muted small mb-0">
                            <?php if ($isHostPC): ?>
                                Metrics are being collected...<br>Refresh in 1-2 minutes
                            <?php elseif ($device['device_type'] === 'router' || $device['device_type'] === 'switch'): ?>
                                Enable SNMP on device<br>Community: <?= $device['snmp_community'] ?>
                            <?php else: ?>
                                Install monitoring agent<br>or enable SNMP
                            <?php endif; ?>
                        </p>
                    </div>
                <?php endif; ?>
            </div>
        </div>
    </div>
</div>

<!-- Metrics and Errors -->
<div class="row mb-4">
    <div class="col-xl-6 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-activity me-2"></i>CPU & Memory History
            </div>
            <div class="card-body">
                <?php if ($hasMetricsHistory): ?>
                    <canvas id="cpuRamChart" height="150"></canvas>
                <?php else: ?>
                    <div class="text-center py-4">
                        <i class="bi bi-graph-up" style="font-size: 3rem; color: var(--sw-text-muted);"></i>
                        <h6 class="mt-3 mb-2">Building Historical Data</h6>
                        <p class="text-muted small mb-0">
                            <?php if ($isHostPC): ?>
                                Local metrics collector is running.<br>
                                Historical charts will appear after ~5 minutes of data collection.
                            <?php else: ?>
                                Enable SNMP or install agent to collect resource history.
                            <?php endif; ?>
                        </p>
                        <?php if (count($metrics) > 0): ?>
                            <div class="mt-3">
                                <span class="badge bg-info"><?= count($metrics) ?> data points collected so far</span>
                            </div>
                        <?php endif; ?>
                    </div>
                <?php endif; ?>
            </div>
        </div>
    </div>
    <div class="col-xl-6 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-exclamation-circle me-2"></i>Network Interface Errors
            </div>
            <div class="card-body">
                <?php
                $hasErrorData = false;
                if (!empty($metrics)) {
                    foreach ($metrics as $m) {
                        if ($m['in_errors'] > 0 || $m['out_errors'] > 0 || $m['in_discards'] > 0 || $m['out_discards'] > 0) {
                            $hasErrorData = true;
                            break;
                        }
                    }
                }
                ?>
                <?php if ($hasErrorData): ?>
                    <canvas id="errorsChart" height="150"></canvas>
                <?php else: ?>
                    <div class="text-center py-4">
                        <i class="bi bi-check-circle" style="font-size: 3rem; color: var(--sw-success);"></i>
                        <h6 class="mt-3 mb-2">No Interface Errors Detected</h6>
                        <p class="text-muted small mb-0">
                            <?php if ($device['device_type'] === 'router' || $device['device_type'] === 'switch'): ?>
                                SNMP interface error counters available via SNMP.<br>
                                Enable SNMP community: <code><?= $device['snmp_community'] ?></code>
                            <?php elseif ($isHostPC): ?>
                                Network interfaces operating normally.<br>
                                No packet loss or errors detected.
                            <?php else: ?>
                                Interface error tracking requires SNMP access.
                            <?php endif; ?>
                        </p>
                    </div>
                <?php endif; ?>
            </div>
        </div>
    </div>
</div>

<!-- Alerts and Syslog -->
<div class="row">
    <div class="col-xl-6 mb-4">
        <div class="card h-100">
            <div class="card-header d-flex justify-content-between align-items-center">
                <span><i class="bi bi-exclamation-triangle me-2"></i>Recent Alerts</span>
                <a href="alerts.php?device_id=<?= $deviceId ?>" class="btn btn-sm btn-outline-primary">View All</a>
            </div>
            <div class="card-body p-0">
                <?php if (empty($alerts)): ?>
                    <div class="p-4 text-center text-muted">No alerts for this device</div>
                <?php else: ?>
                    <div class="table-responsive">
                        <table class="table table-hover mb-0">
                            <thead>
                                <tr>
                                    <th>Severity</th>
                                    <th>Title</th>
                                    <th>Time</th>
                                </tr>
                            </thead>
                            <tbody>
                                <?php foreach ($alerts as $alert): ?>
                                    <tr>
                                        <td>
                                            <span class="badge <?= getSeverityBadge($alert['severity']) ?>">
                                                <?= ucfirst($alert['severity']) ?>
                                            </span>
                                        </td>
                                        <td><?= htmlspecialchars($alert['title']) ?></td>
                                        <td><small><?= timeAgo($alert['ts']) ?></small></td>
                                    </tr>
                                <?php endforeach; ?>
                            </tbody>
                        </table>
                    </div>
                <?php endif; ?>
            </div>
        </div>
    </div>
    <div class="col-xl-6 mb-4">
        <div class="card h-100">
            <div class="card-header d-flex justify-content-between align-items-center">
                <span><i class="bi bi-journal-text me-2"></i>Recent Syslog Events</span>
                <a href="syslog.php?device_id=<?= $deviceId ?>" class="btn btn-sm btn-outline-primary">View All</a>
            </div>
            <div class="card-body p-0">
                <?php if (empty($syslogs)): ?>
                    <div class="p-4 text-center">
                        <i class="bi bi-journal-text" style="font-size: 2rem; color: var(--sw-text-muted);"></i>
                        <h6 class="mt-3 mb-2">No Syslog Events</h6>
                        <p class="text-muted small mb-0">
                            <?php if ($device['syslog_enabled']): ?>
                                Syslog is enabled on device configuration.<br>
                                Configure device to forward logs to: <code><?= $_SERVER['SERVER_ADDR'] ?>:5140</code>
                            <?php else: ?>
                                Syslog is disabled. Enable in device configuration to receive events.
                            <?php endif; ?>
                        </p>
                    </div>
                <?php else: ?>
                    <div class="table-responsive">
                        <table class="table table-hover mb-0">
                            <thead>
                                <tr>
                                    <th>Severity</th>
                                    <th>Event</th>
                                    <th>Message</th>
                                </tr>
                            </thead>
                            <tbody>
                                <?php foreach ($syslogs as $log): ?>
                                    <tr>
                                        <td>
                                            <span class="badge <?= getSyslogSeverityBadge($log['severity']) ?>">
                                                <?= getSyslogSeverity($log['severity']) ?>
                                            </span>
                                        </td>
                                        <td><small><?= $log['event_type'] ?></small></td>
                                        <td><small class="text-truncate d-inline-block" style="max-width: 200px;">
                                            <?= htmlspecialchars($log['message']) ?>
                                        </small></td>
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

<!-- Device Configuration -->
<div class="row">
    <div class="col-md-6 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-info-circle me-2"></i>Device Information
            </div>
            <div class="card-body">
                <table class="table table-sm table-borderless mb-0">
                    <tr>
                        <td class="text-muted" width="40%">Device Type:</td>
                        <td><strong><?= ucfirst($device['device_type']) ?></strong></td>
                    </tr>
                    <tr>
                        <td class="text-muted">System Name:</td>
                        <td><?= htmlspecialchars($device['sys_name'] ?: 'N/A') ?></td>
                    </tr>
                    <tr>
                        <td class="text-muted">Vendor:</td>
                        <td><?= htmlspecialchars($vendor ?: 'Unknown') ?></td>
                    </tr>
                    <tr>
                        <td class="text-muted">Location:</td>
                        <td><?= htmlspecialchars($device['location'] ?: 'Not specified') ?></td>
                    </tr>
                    <tr>
                        <td class="text-muted">Discovery Source:</td>
                        <td>
                            <?php
                            $sourceIcons = [
                                'baseline_host' => '<i class="bi bi-pc"></i> Host Detection',
                                'baseline_gateway' => '<i class="bi bi-router"></i> Gateway Detection',
                                'arp_table' => '<i class="bi bi-table"></i> ARP Table',
                                'arp_scan' => '<i class="bi bi-search"></i> ARP Scan',
                                'nmap' => '<i class="bi bi-shield-check"></i> Nmap Scan',
                                'manual' => '<i class="bi bi-pencil"></i> Manual Entry',
                                'icmp_scan' => '<i class="bi bi-broadcast"></i> ICMP Scan'
                            ];
                            echo $sourceIcons[$device['discovery_source']] ?? ucfirst($device['discovery_source'] ?: 'Unknown');
                            ?>
                        </td>
                    </tr>
                    <tr>
                        <td class="text-muted">First Seen:</td>
                        <td><?= date('M j, Y g:i A', strtotime($device['created_at'])) ?></td>
                    </tr>
                    <tr>
                        <td class="text-muted">Last Seen:</td>
                        <td>
                            <?= $device['last_seen'] ? date('M j, Y g:i A', strtotime($device['last_seen'])) . ' (' . timeAgo($device['last_seen']) . ')' : 'Never' ?>
                        </td>
                    </tr>
                </table>
            </div>
        </div>
    </div>
    <div class="col-md-6 mb-4">
        <div class="card h-100">
            <div class="card-header">
                <i class="bi bi-gear me-2"></i>Monitoring Configuration
            </div>
            <div class="card-body">
                <table class="table table-sm table-borderless mb-0">
                    <tr>
                        <td class="text-muted" width="40%">SNMP Enabled:</td>
                        <td>
                            <?php if ($hasCpuData || $hasRamData): ?>
                                <span class="badge bg-success"><i class="bi bi-check-circle"></i> Active</span>
                            <?php else: ?>
                                <span class="badge bg-secondary"><i class="bi bi-x-circle"></i> Inactive</span>
                            <?php endif; ?>
                        </td>
                    </tr>
                    <tr>
                        <td class="text-muted">SNMP Community:</td>
                        <td><code><?= htmlspecialchars($device['snmp_community']) ?></code></td>
                    </tr>
                    <tr>
                        <td class="text-muted">SNMP Version:</td>
                        <td><?= strtoupper($device['snmp_version']) ?></td>
                    </tr>
                    <tr>
                        <td class="text-muted">SNMP Port:</td>
                        <td><?= $device['snmp_port'] ?></td>
                    </tr>
                    <tr>
                        <td class="text-muted">Syslog Collection:</td>
                        <td>
                            <?php if ($device['syslog_enabled']): ?>
                                <span class="badge bg-success">Enabled</span>
                                <?php if (!empty($syslogs)): ?>
                                    <small class="text-success ms-2"><i class="bi bi-check"></i> Receiving</small>
                                <?php else: ?>
                                    <small class="text-muted ms-2"><i class="bi bi-info-circle"></i> No events yet</small>
                                <?php endif; ?>
                            <?php else: ?>
                                <span class="badge bg-secondary">Disabled</span>
                            <?php endif; ?>
                        </td>
                    </tr>
                    <tr>
                        <td class="text-muted">NetFlow Collection:</td>
                        <td>
                            <?php if ($device['netflow_enabled']): ?>
                                <span class="badge bg-success">Enabled</span>
                            <?php else: ?>
                                <span class="badge bg-secondary">Disabled</span>
                            <?php endif; ?>
                        </td>
                    </tr>
                    <tr>
                        <td class="text-muted">Data Collection:</td>
                        <td>
                            <?php if ($isHostPC): ?>
                                <span class="badge bg-info"><i class="bi bi-pc"></i> Local Metrics</span>
                            <?php elseif ($hasCpuData || $hasRamData): ?>
                                <span class="badge bg-success"><i class="bi bi-activity"></i> SNMP Active</span>
                            <?php else: ?>
                                <span class="badge bg-warning"><i class="bi bi-broadcast"></i> Latency Only</span>
                            <?php endif; ?>
                        </td>
                    </tr>
                </table>
            </div>
        </div>
    </div>
</div>

<script>
// Chart.js dark theme defaults
Chart.defaults.color = '#e2e8f0';
Chart.defaults.borderColor = 'rgba(255, 255, 255, 0.1)';

const metrics = <?= json_encode(array_reverse($metrics)) ?>;
const trafficData = <?= json_encode($trafficData) ?>;
const hasTrafficData = <?= $hasTrafficData ? 'true' : 'false' ?>;
const hasCpuData = <?= $hasCpuData ? 'true' : 'false' ?>;
const hasRamData = <?= $hasRamData ? 'true' : 'false' ?>;
const hasMetricsHistory = <?= $hasMetricsHistory ? 'true' : 'false' ?>;

// Traffic Chart
if (hasTrafficData) {
    const trafficChart = document.getElementById('trafficChart');
    if (trafficChart) {
        new Chart(trafficChart.getContext('2d'), {
            type: 'line',
            data: {
                labels: trafficData.map(d => d.time ? d.time.split(' ')[1] : ''),
                datasets: [{
                    label: 'Bytes In',
                    data: trafficData.map(d => d.bytes_in || 0),
                    borderColor: '#6366f1',
                    backgroundColor: 'rgba(99, 102, 241, 0.1)',
                    fill: true,
                    tension: 0.3
                }, {
                    label: 'Bytes Out',
                    data: trafficData.map(d => d.bytes_out || 0),
                    borderColor: '#22c55e',
                    backgroundColor: 'rgba(34, 197, 94, 0.1)',
                    fill: true,
                    tension: 0.3
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: true, position: 'top' },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                let label = context.dataset.label || '';
                                if (label) {
                                    label += ': ';
                                }
                                const bytes = context.parsed.y;
                                if (bytes > 1024*1024) {
                                    label += (bytes / (1024*1024)).toFixed(2) + ' MB';
                                } else if (bytes > 1024) {
                                    label += (bytes / 1024).toFixed(2) + ' KB';
                                } else {
                                    label += bytes.toFixed(0) + ' B';
                                }
                                return label;
                            }
                        }
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: function(value) {
                                if (value > 1024*1024) {
                                    return (value / (1024*1024)).toFixed(1) + ' MB';
                                } else if (value > 1024) {
                                    return (value / 1024).toFixed(1) + ' KB';
                                }
                                return value + ' B';
                            }
                        }
                    }
                }
            }
        });
    }
}

// Resource Gauge
if (hasCpuData || hasRamData) {
    const resourceChart = document.getElementById('resourceChart');
    if (resourceChart) {
        new Chart(resourceChart.getContext('2d'), {
            type: 'doughnut',
            data: {
                labels: ['CPU Used', 'CPU Available', 'RAM Used', 'RAM Available'],
                datasets: [{
                    data: [
                        <?= $latestMetric['cpu_usage'] ?? 0 ?>,
                        <?= 100 - ($latestMetric['cpu_usage'] ?? 0) ?>,
                        <?= $latestMetric['ram_usage'] ?? 0 ?>,
                        <?= 100 - ($latestMetric['ram_usage'] ?? 0) ?>
                    ],
                    backgroundColor: [
                        '#6366f1',  // CPU used
                        '#334155',  // CPU free
                        '#22c55e',  // RAM used
                        '#334155'   // RAM free
                    ],
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: true,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: { padding: 15, font: { size: 11 } }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return context.label + ': ' + context.parsed.toFixed(1) + '%';
                            }
                        }
                    }
                }
            }
        });
    }
}

// CPU/RAM History
if (hasMetricsHistory) {
    const cpuRamChart = document.getElementById('cpuRamChart');
    if (cpuRamChart) {
        new Chart(cpuRamChart.getContext('2d'), {
            type: 'line',
            data: {
                labels: metrics.map(m => m.ts ? m.ts.split(' ')[1] : ''),
                datasets: [{
                    label: 'CPU %',
                    data: metrics.map(m => m.cpu_usage || 0),
                    borderColor: '#6366f1',
                    backgroundColor: 'rgba(99, 102, 241, 0.1)',
                    fill: true,
                    tension: 0.3
                }, {
                    label: 'RAM %',
                    data: metrics.map(m => m.ram_usage || 0),
                    borderColor: '#22c55e',
                    backgroundColor: 'rgba(34, 197, 94, 0.1)',
                    fill: true,
                    tension: 0.3
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: true, position: 'top' }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        max: 100,
                        ticks: {
                            callback: function(value) {
                                return value + '%';
                            }
                        }
                    }
                }
            }
        });
    }
}

// Errors Chart
<?php if ($hasErrorData): ?>
const errorsChart = document.getElementById('errorsChart');
if (errorsChart) {
    new Chart(errorsChart.getContext('2d'), {
        type: 'bar',
        data: {
            labels: metrics.slice(-20).map(m => m.ts ? m.ts.split(' ')[1] : ''),
            datasets: [{
                label: 'Input Errors',
                data: metrics.slice(-20).map(m => m.in_errors || 0),
                backgroundColor: '#ef4444'
            }, {
                label: 'Output Errors',
                data: metrics.slice(-20).map(m => m.out_errors || 0),
                backgroundColor: '#f59e0b'
            }, {
                label: 'Input Discards',
                data: metrics.slice(-20).map(m => m.in_discards || 0),
                backgroundColor: '#ec4899'
            }, {
                label: 'Output Discards',
                data: metrics.slice(-20).map(m => m.out_discards || 0),
                backgroundColor: '#8b5cf6'
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: true, position: 'top' }
            },
            scales: {
                y: { beginAtZero: true }
            }
        }
    });
}
<?php endif; ?>
</script>

<?php renderFooter(); ?>
