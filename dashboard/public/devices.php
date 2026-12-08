<?php
/**
 * SwatchMonitor - Device Inventory
 */

require_once __DIR__ . '/../includes/layout.php';
requireAuth();

$message = '';
$error = '';

// Handle form submissions
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $action = $_POST['action'] ?? '';

    if ($action === 'add') {
        try {
            $deviceId = addDevice([
                'name' => trim($_POST['name']) ?: null,
                'ip_address' => trim($_POST['ip_address']),
                'device_type' => $_POST['device_type'],
                'location' => trim($_POST['location']),
                'snmp_community' => trim($_POST['snmp_community']),
                'snmp_version' => $_POST['snmp_version'],
                'snmp_port' => (int)$_POST['snmp_port'],
                'syslog_enabled' => isset($_POST['syslog_enabled']) ? 1 : 0,
                'netflow_enabled' => isset($_POST['netflow_enabled']) ? 1 : 0
            ]);
            $message = 'Device added successfully. Run device verification to bring it online.';
        } catch (Exception $e) {
            if (strpos($e->getMessage(), 'Duplicate entry') !== false) {
                $error = 'A device with this IP address already exists';
            } else {
                $error = 'Error adding device: ' . $e->getMessage();
            }
        }
    } elseif ($action === 'delete' && hasRole('admin')) {
        $id = (int)$_POST['device_id'];
        if (deleteDevice($id)) {
            $message = 'Device deleted successfully';
        } else {
            $error = 'Error deleting device';
        }
    } elseif ($action === 'disable' && hasRole('operator')) {
        $id = (int)$_POST['device_id'];
        if (disableDevice($id)) {
            $message = 'Device monitoring disabled';
        }
    } elseif ($action === 'enable' && hasRole('operator')) {
        $id = (int)$_POST['device_id'];
        if (enableDevice($id)) {
            $message = 'Device re-enabled. Run device verification to bring it online.';
        }
    }
}

$devices = getAllDevices();
$stats = getDeviceStats();

renderHeader('Devices', 'devices');
?>

<!-- Page Header -->
<div class="d-flex justify-content-between align-items-center mb-4">
    <div class="page-header">
        <h1 class="page-title">Device Inventory</h1>
        <p class="page-subtitle">Manage and monitor your network infrastructure</p>
    </div>
    <button class="btn btn-primary" data-bs-toggle="modal" data-bs-target="#addDeviceModal">
        <i class="bi bi-plus-lg me-2"></i>Add Device
    </button>
</div>

<?php if ($message): ?>
    <div class="alert alert-success alert-dismissible fade show">
        <i class="bi bi-check-circle me-2"></i><?= htmlspecialchars($message) ?>
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    </div>
<?php endif; ?>

<?php if ($error): ?>
    <div class="alert alert-danger alert-dismissible fade show">
        <i class="bi bi-exclamation-circle me-2"></i><?= htmlspecialchars($error) ?>
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    </div>
<?php endif; ?>

<!-- Status Summary Cards -->
<div class="row mb-4">
    <div class="col">
        <div class="d-flex flex-wrap gap-2">
            <div class="sw-stat-card success" style="flex: 1; min-width: 150px; padding: 1rem;">
                <div class="d-flex align-items-center gap-3">
                    <div class="sw-device-status online"></div>
                    <div>
                        <div class="sw-stat-value" style="font-size: 1.5rem;"><?= $stats['online'] ?? 0 ?></div>
                        <div class="sw-stat-label">Online</div>
                    </div>
                </div>
            </div>
            <div class="sw-stat-card info" style="flex: 1; min-width: 150px; padding: 1rem;">
                <div class="d-flex align-items-center gap-3">
                    <div class="sw-device-status verified"></div>
                    <div>
                        <div class="sw-stat-value" style="font-size: 1.5rem;"><?= $stats['verified'] ?? 0 ?></div>
                        <div class="sw-stat-label">Verified</div>
                    </div>
                </div>
            </div>
            <div class="sw-stat-card warning" style="flex: 1; min-width: 150px; padding: 1rem;">
                <div class="d-flex align-items-center gap-3">
                    <div class="sw-device-status pending"></div>
                    <div>
                        <div class="sw-stat-value" style="font-size: 1.5rem;"><?= $stats['pending'] ?? 0 ?></div>
                        <div class="sw-stat-label">Pending</div>
                    </div>
                </div>
            </div>
            <div class="sw-stat-card danger" style="flex: 1; min-width: 150px; padding: 1rem;">
                <div class="d-flex align-items-center gap-3">
                    <div class="sw-device-status offline"></div>
                    <div>
                        <div class="sw-stat-value" style="font-size: 1.5rem;"><?= $stats['offline'] ?? 0 ?></div>
                        <div class="sw-stat-label">Offline</div>
                    </div>
                </div>
            </div>
            <div class="sw-stat-card" style="flex: 1; min-width: 150px; padding: 1rem;">
                <div class="d-flex align-items-center gap-3">
                    <div class="sw-device-status disabled"></div>
                    <div>
                        <div class="sw-stat-value" style="font-size: 1.5rem;"><?= $stats['disabled'] ?? 0 ?></div>
                        <div class="sw-stat-label">Disabled</div>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Device List -->
<div class="card">
    <div class="card-header">
        <h5 class="card-title"><i class="bi bi-hdd-stack me-2"></i>All Devices</h5>
        <span class="badge badge-soft-primary"><?= count($devices) ?> total</span>
    </div>
    <div class="card-body p-0">
        <?php if (empty($devices)): ?>
            <div class="empty-state">
                <div class="empty-state-icon">
                    <i class="bi bi-hdd-network"></i>
                </div>
                <div class="empty-state-title">No Devices Registered</div>
                <div class="empty-state-desc mb-4">Add your first device to start monitoring your network infrastructure.</div>
                <button class="btn btn-primary" data-bs-toggle="modal" data-bs-target="#addDeviceModal">
                    <i class="bi bi-plus-lg me-2"></i>Add Your First Device
                </button>
            </div>
        <?php else: ?>
            <div class="table-responsive">
                <table class="table mb-0">
                    <thead>
                        <tr>
                            <th>Status</th>
                            <th>Device</th>
                            <th>Type</th>
                            <th>Location</th>
                            <th>Last Seen</th>
                            <th class="text-end">Actions</th>
                        </tr>
                    </thead>
                    <tbody>
                        <?php foreach ($devices as $device): ?>
                        <tr class="<?= $device['status'] === 'disabled' ? 'opacity-50' : '' ?>">
                            <td>
                                <span class="badge <?= getStatusBadge($device['status']) ?>">
                                    <?= ucfirst($device['status']) ?>
                                </span>
                                <?php if ($device['last_error'] && $device['status'] === 'pending'): ?>
                                    <br><small class="text-danger" title="<?= htmlspecialchars($device['last_error']) ?>">
                                        <i class="bi bi-exclamation-circle"></i> Verification failed
                                    </small>
                                <?php endif; ?>
                            </td>
                            <td>
                                <?php if ($device['status'] !== 'pending' && $device['status'] !== 'disabled'): ?>
                                    <a href="device.php?id=<?= $device['id'] ?>" class="sw-device-card" style="display: inline-flex; padding: 0.5rem; border: none; background: transparent;">
                                        <div class="sw-device-status <?= $device['status'] ?>"></div>
                                        <div class="sw-device-info">
                                            <div class="sw-device-name"><?= htmlspecialchars($device['name'] ?: $device['sys_name'] ?: $device['ip_address']) ?></div>
                                            <div class="sw-device-ip"><?= htmlspecialchars($device['ip_address']) ?></div>
                                        </div>
                                    </a>
                                <?php else: ?>
                                    <div style="display: inline-flex; align-items: center; gap: 1rem; padding: 0.5rem 0;">
                                        <div class="sw-device-status <?= $device['status'] ?>"></div>
                                        <div>
                                            <div class="fw-medium"><?= htmlspecialchars($device['name'] ?: $device['ip_address']) ?></div>
                                            <code class="sw-device-ip"><?= htmlspecialchars($device['ip_address']) ?></code>
                                        </div>
                                    </div>
                                <?php endif; ?>
                            </td>
                            <td>
                                <i class="bi bi-<?= getDeviceIcon($device['device_type']) ?> me-1 text-muted"></i>
                                <?= ucfirst($device['device_type']) ?>
                            </td>
                            <td>
                                <?php if ($device['location']): ?>
                                    <i class="bi bi-geo-alt me-1 text-muted"></i><?= htmlspecialchars($device['location']) ?>
                                <?php else: ?>
                                    <span class="text-muted">-</span>
                                <?php endif; ?>
                            </td>
                            <td>
                                <?php if ($device['last_seen']): ?>
                                    <small><?= timeAgo($device['last_seen']) ?></small>
                                <?php else: ?>
                                    <small class="text-muted">Never</small>
                                <?php endif; ?>
                            </td>
                            <td class="text-end">
                                <?php if ($device['status'] !== 'pending' && $device['status'] !== 'disabled'): ?>
                                    <a href="device.php?id=<?= $device['id'] ?>" class="btn btn-sm btn-outline-primary" title="View Details">
                                        <i class="bi bi-eye"></i>
                                    </a>
                                <?php endif; ?>

                                <?php if (hasRole('operator')): ?>
                                    <?php if ($device['status'] === 'disabled'): ?>
                                        <form method="POST" class="d-inline">
                                            <input type="hidden" name="action" value="enable">
                                            <input type="hidden" name="device_id" value="<?= $device['id'] ?>">
                                            <button type="submit" class="btn btn-sm btn-outline-success" title="Enable">
                                                <i class="bi bi-play-circle"></i>
                                            </button>
                                        </form>
                                    <?php else: ?>
                                        <form method="POST" class="d-inline" onsubmit="return confirm('Disable monitoring for this device?')">
                                            <input type="hidden" name="action" value="disable">
                                            <input type="hidden" name="device_id" value="<?= $device['id'] ?>">
                                            <button type="submit" class="btn btn-sm btn-outline-secondary" title="Disable">
                                                <i class="bi bi-pause-circle"></i>
                                            </button>
                                        </form>
                                    <?php endif; ?>
                                <?php endif; ?>

                                <?php if (hasRole('admin')): ?>
                                    <form method="POST" class="d-inline" onsubmit="return confirm('Delete this device and all its data?')">
                                        <input type="hidden" name="action" value="delete">
                                        <input type="hidden" name="device_id" value="<?= $device['id'] ?>">
                                        <button type="submit" class="btn btn-sm btn-outline-danger" title="Delete">
                                            <i class="bi bi-trash"></i>
                                        </button>
                                    </form>
                                <?php endif; ?>
                            </td>
                        </tr>
                        <?php endforeach; ?>
                    </tbody>
                </table>
            </div>
        <?php endif; ?>
    </div>
</div>

<!-- Add Device Modal -->
<div class="modal fade" id="addDeviceModal" tabindex="-1">
    <div class="modal-dialog modal-lg">
        <div class="modal-content">
            <form method="POST">
                <input type="hidden" name="action" value="add">
                <div class="modal-header">
                    <h5 class="modal-title"><i class="bi bi-plus-circle me-2"></i>Add New Device</h5>
                    <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                </div>
                <div class="modal-body">
                    <div class="alert alert-info">
                        <i class="bi bi-info-circle me-2"></i>
                        <strong>Device Workflow:</strong> New devices start as <span class="badge bg-warning text-dark">Pending</span>.
                        Run the device verifier to bring them <span class="badge bg-success">Online</span>.
                    </div>

                    <div class="row">
                        <div class="col-md-6 mb-3">
                            <label class="form-label">IP Address <span class="text-danger">*</span></label>
                            <input type="text" name="ip_address" class="form-control" required
                                   placeholder="192.168.1.1"
                                   pattern="^((25[0-5]|(2[0-4]|1\d|[1-9]|)\d)\.?\b){4}$">
                        </div>
                        <div class="col-md-6 mb-3">
                            <label class="form-label">Device Name <small class="text-muted">(auto-detected)</small></label>
                            <input type="text" name="name" class="form-control" placeholder="Leave empty to auto-detect via SNMP">
                        </div>
                    </div>

                    <div class="row">
                        <div class="col-md-6 mb-3">
                            <label class="form-label">Device Type</label>
                            <select name="device_type" class="form-select">
                                <option value="other">Other</option>
                                <option value="router">Router</option>
                                <option value="switch">Switch</option>
                                <option value="firewall">Firewall</option>
                                <option value="server">Server</option>
                                <option value="access_point">Access Point</option>
                            </select>
                        </div>
                        <div class="col-md-6 mb-3">
                            <label class="form-label">Location</label>
                            <input type="text" name="location" class="form-control" placeholder="Server Room, Floor 2, etc.">
                        </div>
                    </div>

                    <hr class="my-4">

                    <h6 class="mb-3"><i class="bi bi-gear me-2"></i>SNMP Configuration</h6>
                    <div class="row">
                        <div class="col-md-6 mb-3">
                            <label class="form-label">Community String <span class="text-danger">*</span></label>
                            <input type="text" name="snmp_community" class="form-control" value="public" required>
                        </div>
                        <div class="col-md-3 mb-3">
                            <label class="form-label">Version</label>
                            <select name="snmp_version" class="form-select">
                                <option value="v2c">v2c</option>
                                <option value="v1">v1</option>
                            </select>
                        </div>
                        <div class="col-md-3 mb-3">
                            <label class="form-label">Port</label>
                            <input type="number" name="snmp_port" class="form-control" value="161">
                        </div>
                    </div>

                    <div class="row">
                        <div class="col-md-6">
                            <div class="form-check">
                                <input type="checkbox" name="syslog_enabled" class="form-check-input" id="syslogEnabled" checked>
                                <label class="form-check-label" for="syslogEnabled">
                                    <i class="bi bi-terminal me-1"></i>Receive Syslog
                                </label>
                            </div>
                        </div>
                        <div class="col-md-6">
                            <div class="form-check">
                                <input type="checkbox" name="netflow_enabled" class="form-check-input" id="netflowEnabled" checked>
                                <label class="form-check-label" for="netflowEnabled">
                                    <i class="bi bi-arrow-left-right me-1"></i>Receive NetFlow
                                </label>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="modal-footer">
                    <button type="button" class="btn btn-outline-secondary" data-bs-dismiss="modal">Cancel</button>
                    <button type="submit" class="btn btn-primary">
                        <i class="bi bi-plus-lg me-2"></i>Add Device
                    </button>
                </div>
            </form>
        </div>
    </div>
</div>

<?php
function getDeviceIcon(string $type): string {
    $icons = [
        'router' => 'router',
        'switch' => 'diagram-3',
        'firewall' => 'shield',
        'server' => 'server',
        'access_point' => 'wifi',
        'other' => 'hdd'
    ];
    return $icons[$type] ?? 'hdd';
}

renderFooter();
?>
