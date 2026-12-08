<?php
/**
 * Layout helper functions
 */

require_once __DIR__ . '/db.php';
require_once __DIR__ . '/auth.php';

/**
 * Render page header
 */
function renderHeader(string $title, string $activePage = ''): void {
    $user = getCurrentUser();
    $alertStats = getAlertStats();
    $tagline = defined('APP_TAGLINE') ? APP_TAGLINE : 'Network Monitoring';
    ?>
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title><?= htmlspecialchars($title) ?> - <?= APP_NAME ?></title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.10.0/font/bootstrap-icons.css" rel="stylesheet">
    <link href="assets/css/style.css?v=<?= time() ?>" rel="stylesheet">
    <style>
        /* CRITICAL: Force white text on all headings */
        h1, h2, h3, h4, h5, h6,
        .h1, .h2, .h3, .h4, .h5, .h6,
        .card-title, .page-title, .sw-stat-label,
        h1 *, h2 *, h3 *, h4 *, h5 *, h6 * {
            color: #ffffff !important;
        }

        .text-muted {
            color: #94a3b8 !important;
        }
    </style>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect fill='%236366f1' rx='15' width='100' height='100'/%3E%3Cpath fill='white' d='M30 50 L50 30 L70 50 L50 70 Z'/%3E%3C/svg%3E">
</head>
<body>
    <nav class="navbar navbar-expand-lg navbar-dark">
        <div class="container-fluid">
            <a class="navbar-brand" href="overview.php">
                <span class="brand-icon"><i class="bi bi-hdd-network"></i></span>
                <span class="brand-text">
                    <span class="brand-name"><?= APP_NAME ?></span>
                    <span class="brand-tagline"><?= $tagline ?></span>
                </span>
            </a>
            <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#navbarNav">
                <span class="navbar-toggler-icon"></span>
            </button>
            <div class="collapse navbar-collapse" id="navbarNav">
                <ul class="navbar-nav me-auto">
                    <li class="nav-item">
                        <a class="nav-link <?= $activePage === 'overview' ? 'active' : '' ?>" href="overview.php">
                            <i class="bi bi-grid-1x2-fill"></i>Dashboard
                        </a>
                    </li>
                    <li class="nav-item">
                        <a class="nav-link <?= $activePage === 'devices' ? 'active' : '' ?>" href="devices.php">
                            <i class="bi bi-hdd-stack-fill"></i>Devices
                        </a>
                    </li>
                    <li class="nav-item">
                        <a class="nav-link <?= $activePage === 'alerts' ? 'active' : '' ?>" href="alerts.php">
                            <i class="bi bi-bell-fill"></i>Alerts
                            <?php if ($alertStats['open'] > 0): ?>
                                <span class="badge bg-danger"><?= $alertStats['open'] ?></span>
                            <?php endif; ?>
                        </a>
                    </li>
                    <li class="nav-item">
                        <a class="nav-link <?= $activePage === 'syslog' ? 'active' : '' ?>" href="syslog.php">
                            <i class="bi bi-terminal-fill"></i>Syslog
                        </a>
                    </li>
                    <li class="nav-item">
                        <a class="nav-link <?= $activePage === 'topology' ? 'active' : '' ?>" href="topology.php">
                            <i class="bi bi-diagram-3-fill"></i>Topology
                        </a>
                    </li>
                    <li class="nav-item">
                        <a class="nav-link <?= $activePage === 'reports' ? 'active' : '' ?>" href="reports.php">
                            <i class="bi bi-graph-up-arrow"></i>Reports
                        </a>
                    </li>
                </ul>
                <ul class="navbar-nav">
                    <li class="nav-item dropdown">
                        <a class="nav-link dropdown-toggle" href="#" data-bs-toggle="dropdown">
                            <i class="bi bi-person-circle"></i>
                            <span class="d-none d-lg-inline ms-1"><?= htmlspecialchars($user['username'] ?? 'Guest') ?></span>
                        </a>
                        <ul class="dropdown-menu dropdown-menu-end">
                            <li><span class="dropdown-item-text"><small class="text-muted">Signed in as</small><br><strong><?= htmlspecialchars($user['username'] ?? 'Guest') ?></strong></span></li>
                            <li><hr class="dropdown-divider"></li>
                            <li><a class="dropdown-item" href="logout.php"><i class="bi bi-box-arrow-right me-2"></i>Sign Out</a></li>
                        </ul>
                    </li>
                </ul>
            </div>
        </div>
    </nav>
    <main class="container-fluid py-4">
    <?php
}

/**
 * Render page footer
 */
function renderFooter(): void {
    ?>
    </main>
    <footer class="py-3 mt-auto">
        <div class="container-fluid">
            <div class="row">
                <div class="col text-center">
                    <small><?= APP_NAME ?> v<?= APP_VERSION ?> &bull; Enterprise Network Monitoring Platform &bull; &copy; <?= date('Y') ?></small>
                </div>
            </div>
        </div>
    </footer>
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
    <script src="assets/js/app.js"></script>
</body>
</html>
    <?php
}

/**
 * Render alert message
 */
function renderAlert(string $message, string $type = 'info'): void {
    echo '<div class="alert alert-' . $type . ' alert-dismissible fade show" role="alert">';
    echo htmlspecialchars($message);
    echo '<button type="button" class="btn-close" data-bs-dismiss="alert"></button>';
    echo '</div>';
}

/**
 * Format bytes to human readable
 */
function formatBytes(int $bytes, int $precision = 2): string {
    $units = ['B', 'KB', 'MB', 'GB', 'TB'];

    $bytes = max($bytes, 0);
    $pow = floor(($bytes ? log($bytes) : 0) / log(1024));
    $pow = min($pow, count($units) - 1);

    return round($bytes / pow(1024, $pow), $precision) . ' ' . $units[$pow];
}

/**
 * Format relative time
 */
function timeAgo(?string $datetime): string {
    if (!$datetime) return 'Never';

    $time = strtotime($datetime);
    $diff = time() - $time;

    if ($diff < 60) return 'Just now';
    if ($diff < 3600) return floor($diff / 60) . ' min ago';
    if ($diff < 86400) return floor($diff / 3600) . ' hours ago';
    if ($diff < 604800) return floor($diff / 86400) . ' days ago';

    return date('M j, Y', $time);
}

/**
 * Get severity badge class
 */
function getSeverityBadge(string $severity): string {
    $badges = [
        'critical' => 'bg-danger',
        'high' => 'bg-warning text-dark',
        'medium' => 'bg-info',
        'low' => 'bg-secondary'
    ];
    return $badges[$severity] ?? 'bg-secondary';
}

/**
 * Get status badge class
 */
function getStatusBadge(string $status): string {
    $badges = [
        // Device statuses
        'pending' => 'bg-warning text-dark',
        'verified' => 'bg-info',
        'online' => 'bg-success',
        'offline' => 'bg-danger',
        'disabled' => 'bg-secondary',
        // Alert statuses
        'open' => 'bg-warning text-dark',
        'acknowledged' => 'bg-info',
        'resolved' => 'bg-success',
        'closed' => 'bg-secondary'
    ];
    return $badges[$status] ?? 'bg-secondary';
}

/**
 * Get syslog severity name
 */
function getSyslogSeverity(int $severity): string {
    $names = [
        0 => 'Emergency',
        1 => 'Alert',
        2 => 'Critical',
        3 => 'Error',
        4 => 'Warning',
        5 => 'Notice',
        6 => 'Info',
        7 => 'Debug'
    ];
    return $names[$severity] ?? 'Unknown';
}

/**
 * Get syslog severity badge
 */
function getSyslogSeverityBadge(int $severity): string {
    if ($severity <= 2) return 'bg-danger';
    if ($severity <= 3) return 'bg-warning text-dark';
    if ($severity <= 4) return 'bg-info';
    return 'bg-secondary';
}
