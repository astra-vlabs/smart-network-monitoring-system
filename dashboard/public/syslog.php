<?php
/**
 * Syslog Events Page
 */

require_once __DIR__ . '/../includes/layout.php';
requireAuth();

// Get filters
$filters = [
    'device_id' => (int)($_GET['device_id'] ?? 0),
    'severity' => isset($_GET['severity']) && $_GET['severity'] !== '' ? (int)$_GET['severity'] : null,
    'event_type' => $_GET['event_type'] ?? '',
];

$events = getSyslogEvents(array_filter($filters, fn($v) => $v !== null && $v !== '' && $v !== 0), 200);
$devices = getAllDevices();

renderHeader('Syslog', 'syslog');
?>

<div class="row mb-4">
    <div class="col">
        <h4><i class="bi bi-journal-text me-2"></i>Syslog Events</h4>
    </div>
</div>

<!-- Filters -->
<div class="card mb-4">
    <div class="card-body">
        <form method="GET" class="row g-3">
            <div class="col-md-3">
                <label class="form-label">Device</label>
                <select name="device_id" class="form-select">
                    <option value="">All Devices</option>
                    <?php foreach ($devices as $d): ?>
                        <option value="<?= $d['id'] ?>" <?= $filters['device_id'] == $d['id'] ? 'selected' : '' ?>>
                            <?= htmlspecialchars($d['name']) ?>
                        </option>
                    <?php endforeach; ?>
                </select>
            </div>
            <div class="col-md-3">
                <label class="form-label">Severity</label>
                <select name="severity" class="form-select">
                    <option value="">All Severities</option>
                    <option value="0" <?= $filters['severity'] === 0 ? 'selected' : '' ?>>Emergency</option>
                    <option value="1" <?= $filters['severity'] === 1 ? 'selected' : '' ?>>Alert</option>
                    <option value="2" <?= $filters['severity'] === 2 ? 'selected' : '' ?>>Critical</option>
                    <option value="3" <?= $filters['severity'] === 3 ? 'selected' : '' ?>>Error</option>
                    <option value="4" <?= $filters['severity'] === 4 ? 'selected' : '' ?>>Warning</option>
                    <option value="5" <?= $filters['severity'] === 5 ? 'selected' : '' ?>>Notice</option>
                    <option value="6" <?= $filters['severity'] === 6 ? 'selected' : '' ?>>Info</option>
                    <option value="7" <?= $filters['severity'] === 7 ? 'selected' : '' ?>>Debug</option>
                </select>
            </div>
            <div class="col-md-3">
                <label class="form-label">Event Type</label>
                <select name="event_type" class="form-select">
                    <option value="">All Types</option>
                    <option value="LINK_DOWN" <?= $filters['event_type'] === 'LINK_DOWN' ? 'selected' : '' ?>>Link Down</option>
                    <option value="LINK_UP" <?= $filters['event_type'] === 'LINK_UP' ? 'selected' : '' ?>>Link Up</option>
                    <option value="AUTH_FAIL" <?= $filters['event_type'] === 'AUTH_FAIL' ? 'selected' : '' ?>>Auth Failure</option>
                    <option value="CONFIG_CHANGE" <?= $filters['event_type'] === 'CONFIG_CHANGE' ? 'selected' : '' ?>>Config Change</option>
                    <option value="FIREWALL_DENY" <?= $filters['event_type'] === 'FIREWALL_DENY' ? 'selected' : '' ?>>Firewall Deny</option>
                    <option value="GENERAL" <?= $filters['event_type'] === 'GENERAL' ? 'selected' : '' ?>>General</option>
                </select>
            </div>
            <div class="col-md-3">
                <label class="form-label">&nbsp;</label>
                <div>
                    <button type="submit" class="btn btn-primary">
                        <i class="bi bi-filter me-1"></i>Filter
                    </button>
                    <a href="syslog.php" class="btn btn-secondary">Clear</a>
                </div>
            </div>
        </form>
    </div>
</div>

<!-- Events Table -->
<div class="card">
    <div class="card-body p-0">
        <div class="table-responsive">
            <table class="table table-hover table-sm mb-0">
                <thead class="table-light">
                    <tr>
                        <th style="width: 140px;">Time</th>
                        <th style="width: 100px;">Severity</th>
                        <th style="width: 120px;">Type</th>
                        <th style="width: 150px;">Device</th>
                        <th>Message</th>
                    </tr>
                </thead>
                <tbody>
                    <?php if (empty($events)): ?>
                        <tr>
                            <td colspan="5" class="text-center py-4 text-muted">
                                <i class="bi bi-inbox display-4"></i>
                                <p class="mt-2">No syslog events found</p>
                            </td>
                        </tr>
                    <?php else: ?>
                        <?php foreach ($events as $event): ?>
                            <tr>
                                <td>
                                    <small><?= date('M j H:i:s', strtotime($event['ts'])) ?></small>
                                </td>
                                <td>
                                    <span class="badge <?= getSyslogSeverityBadge($event['severity']) ?>">
                                        <?= getSyslogSeverity($event['severity']) ?>
                                    </span>
                                </td>
                                <td>
                                    <span class="badge bg-secondary"><?= $event['event_type'] ?></span>
                                </td>
                                <td>
                                    <?php if ($event['device_id']): ?>
                                        <a href="device.php?id=<?= $event['device_id'] ?>">
                                            <?= htmlspecialchars($event['device_name'] ?? $event['hostname']) ?>
                                        </a>
                                    <?php else: ?>
                                        <code><?= htmlspecialchars($event['source_ip'] ?? $event['hostname']) ?></code>
                                    <?php endif; ?>
                                </td>
                                <td>
                                    <code class="text-wrap" style="font-size: 0.85em;">
                                        <?= htmlspecialchars($event['message']) ?>
                                    </code>
                                </td>
                            </tr>
                        <?php endforeach; ?>
                    <?php endif; ?>
                </tbody>
            </table>
        </div>
    </div>
    <div class="card-footer text-muted">
        Showing <?= count($events) ?> events
    </div>
</div>

<?php renderFooter(); ?>
