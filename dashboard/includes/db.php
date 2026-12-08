<?php
/**
 * Database connection and helper functions
 */

require_once __DIR__ . '/config.php';

/**
 * Get PDO database connection
 */
function getDB(): PDO {
    static $pdo = null;

    if ($pdo === null) {
        $dsn = sprintf(
            'mysql:host=%s;port=%d;dbname=%s;charset=utf8mb4',
            DB_HOST,
            DB_PORT,
            DB_NAME
        );

        $options = [
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
            PDO::ATTR_EMULATE_PREPARES => false,
        ];

        $pdo = new PDO($dsn, DB_USER, DB_PASSWORD, $options);
    }

    return $pdo;
}

/**
 * Execute a query and return all results
 */
function dbQuery(string $sql, array $params = []): array {
    $stmt = getDB()->prepare($sql);
    $stmt->execute($params);
    return $stmt->fetchAll();
}

/**
 * Execute a query and return single row
 */
function dbQueryOne(string $sql, array $params = []): ?array {
    $stmt = getDB()->prepare($sql);
    $stmt->execute($params);
    $result = $stmt->fetch();
    return $result ?: null;
}

/**
 * Execute insert/update/delete and return affected rows
 */
function dbExecute(string $sql, array $params = []): int {
    $stmt = getDB()->prepare($sql);
    $stmt->execute($params);
    return $stmt->rowCount();
}

/**
 * Get last insert ID
 */
function dbLastId(): string {
    return getDB()->lastInsertId();
}

// ============ Device Functions ============

function getAllDevices(): array {
    return dbQuery("SELECT * FROM devices ORDER BY name");
}

function getDeviceById(int $id): ?array {
    return dbQueryOne("SELECT * FROM devices WHERE id = ?", [$id]);
}

function getDeviceStats(): array {
    return dbQueryOne("
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN status = 'online' THEN 1 ELSE 0 END) as online,
            SUM(CASE WHEN status = 'offline' THEN 1 ELSE 0 END) as offline,
            SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) as pending,
            SUM(CASE WHEN status = 'verified' THEN 1 ELSE 0 END) as verified,
            SUM(CASE WHEN status = 'disabled' THEN 1 ELSE 0 END) as disabled
        FROM devices
    ");
}

function addDevice(array $data): int {
    dbExecute("
        INSERT INTO devices (name, ip_address, device_type, location, snmp_community, snmp_version, snmp_port, syslog_enabled, netflow_enabled, status, discovery_source)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 'manual')
    ", [
        $data['name'] ?: null,
        $data['ip_address'],
        $data['device_type'] ?? 'other',
        $data['location'] ?? '',
        $data['snmp_community'] ?? 'public',
        $data['snmp_version'] ?? 'v2c',
        $data['snmp_port'] ?? 161,
        $data['syslog_enabled'] ?? 1,
        $data['netflow_enabled'] ?? 1
    ]);
    return (int)dbLastId();
}

function verifyDevice(int $id): bool {
    // This triggers verification - actual verification done by Python script
    return dbExecute("UPDATE devices SET status = 'pending', last_error = NULL WHERE id = ? AND status != 'disabled'", [$id]) > 0;
}

function disableDevice(int $id): bool {
    return dbExecute("UPDATE devices SET status = 'disabled' WHERE id = ?", [$id]) > 0;
}

function enableDevice(int $id): bool {
    return dbExecute("UPDATE devices SET status = 'pending' WHERE id = ? AND status = 'disabled'", [$id]) > 0;
}

function updateDevice(int $id, array $data): bool {
    $fields = [];
    $params = [];

    foreach (['name', 'ip_address', 'device_type', 'location', 'snmp_community', 'snmp_version', 'snmp_port', 'syslog_enabled', 'netflow_enabled'] as $field) {
        if (isset($data[$field])) {
            $fields[] = "$field = ?";
            $params[] = $data[$field];
        }
    }

    if (empty($fields)) return false;

    $params[] = $id;
    return dbExecute("UPDATE devices SET " . implode(', ', $fields) . " WHERE id = ?", $params) > 0;
}

function deleteDevice(int $id): bool {
    return dbExecute("DELETE FROM devices WHERE id = ?", [$id]) > 0;
}

// ============ Metrics Functions ============

function getLatestMetrics(int $deviceId, int $limit = 60): array {
    return dbQuery("
        SELECT * FROM snmp_metrics
        WHERE device_id = ?
        ORDER BY ts DESC
        LIMIT ?
    ", [$deviceId, $limit]);
}

function getMetricsInRange(int $deviceId, string $start, string $end): array {
    return dbQuery("
        SELECT * FROM snmp_metrics
        WHERE device_id = ? AND ts BETWEEN ? AND ?
        ORDER BY ts ASC
    ", [$deviceId, $start, $end]);
}

function getTrafficSummary(string $period = '1 HOUR'): array {
    return dbQueryOne("
        SELECT
            SUM(in_octets) as total_in,
            SUM(out_octets) as total_out,
            AVG(cpu_usage) as avg_cpu,
            AVG(ram_usage) as avg_ram
        FROM snmp_metrics
        WHERE ts > DATE_SUB(NOW(), INTERVAL $period)
    ");
}

function getCurrentBandwidth(): array {
    // Get last 2 metrics to calculate rate
    $result = dbQuery("
        SELECT device_id, ts, in_octets, out_octets
        FROM snmp_metrics
        WHERE ts > DATE_SUB(NOW(), INTERVAL 2 MINUTE)
        ORDER BY ts DESC
        LIMIT 2
    ");

    if (count($result) < 2) {
        return ['upload_bps' => 0, 'download_bps' => 0, 'has_data' => false];
    }

    $latest = $result[0];
    $previous = $result[1];

    $timeDiff = strtotime($latest['ts']) - strtotime($previous['ts']);
    if ($timeDiff <= 0) {
        return ['upload_bps' => 0, 'download_bps' => 0, 'has_data' => false];
    }

    $uploadBps = max(0, ($latest['out_octets'] - $previous['out_octets']) / $timeDiff);
    $downloadBps = max(0, ($latest['in_octets'] - $previous['in_octets']) / $timeDiff);

    return [
        'upload_bps' => $uploadBps,
        'download_bps' => $downloadBps,
        'has_data' => true
    ];
}

// ============ Syslog Functions ============

function getSyslogEvents(array $filters = [], int $limit = 100): array {
    $where = ["1=1"];
    $params = [];

    if (!empty($filters['device_id'])) {
        $where[] = "s.device_id = ?";
        $params[] = $filters['device_id'];
    }
    if (!empty($filters['severity'])) {
        $where[] = "s.severity <= ?";
        $params[] = $filters['severity'];
    }
    if (!empty($filters['event_type'])) {
        $where[] = "s.event_type = ?";
        $params[] = $filters['event_type'];
    }
    if (!empty($filters['start'])) {
        $where[] = "s.ts >= ?";
        $params[] = $filters['start'];
    }
    if (!empty($filters['end'])) {
        $where[] = "s.ts <= ?";
        $params[] = $filters['end'];
    }

    $params[] = $limit;

    return dbQuery("
        SELECT s.*, d.name as device_name
        FROM syslog_events s
        LEFT JOIN devices d ON s.device_id = d.id
        WHERE " . implode(' AND ', $where) . "
        ORDER BY s.ts DESC
        LIMIT ?
    ", $params);
}

// ============ Alert Functions ============

function getAlerts(array $filters = [], int $limit = 100): array {
    $where = ["1=1"];
    $params = [];

    if (!empty($filters['status'])) {
        $where[] = "a.status = ?";
        $params[] = $filters['status'];
    }
    if (!empty($filters['severity'])) {
        $where[] = "a.severity = ?";
        $params[] = $filters['severity'];
    }
    if (!empty($filters['device_id'])) {
        $where[] = "a.device_id = ?";
        $params[] = $filters['device_id'];
    }
    if (!empty($filters['start'])) {
        $where[] = "a.ts >= ?";
        $params[] = $filters['start'];
    }
    if (!empty($filters['end'])) {
        $where[] = "a.ts <= ?";
        $params[] = $filters['end'];
    }

    $params[] = $limit;

    return dbQuery("
        SELECT a.*, d.name as device_name
        FROM anomaly_alerts a
        LEFT JOIN devices d ON a.device_id = d.id
        WHERE " . implode(' AND ', $where) . "
        ORDER BY a.ts DESC
        LIMIT ?
    ", $params);
}

function getAlertStats(): array {
    return dbQueryOne("
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) as open,
            SUM(CASE WHEN status = 'resolved' OR status = 'closed' THEN 1 ELSE 0 END) as resolved,
            SUM(CASE WHEN status = 'open' AND severity = 'critical' THEN 1 ELSE 0 END) as critical,
            SUM(CASE WHEN status = 'open' AND severity = 'high' THEN 1 ELSE 0 END) as high,
            SUM(CASE WHEN status = 'open' AND severity = 'medium' THEN 1 ELSE 0 END) as medium,
            SUM(CASE WHEN status = 'open' AND severity = 'low' THEN 1 ELSE 0 END) as low
        FROM anomaly_alerts
    ");
}

function updateAlertStatus(int $id, string $status, ?string $resolvedBy = null): bool {
    if (in_array($status, ['resolved', 'closed'])) {
        return dbExecute("
            UPDATE anomaly_alerts
            SET status = ?, resolved_at = NOW(), resolved_by = ?
            WHERE id = ?
        ", [$status, $resolvedBy, $id]) > 0;
    }
    return dbExecute("UPDATE anomaly_alerts SET status = ? WHERE id = ?", [$status, $id]) > 0;
}

// ============ NetFlow Functions ============

function getNetflowSummary(string $period = '1 HOUR'): array {
    return dbQuery("
        SELECT
            ts_bucket,
            SUM(bytes) as total_bytes,
            SUM(packets) as total_packets,
            COUNT(DISTINCT src_ip) as unique_sources,
            COUNT(DISTINCT dst_ip) as unique_destinations
        FROM netflow_summary
        WHERE ts_bucket > DATE_SUB(NOW(), INTERVAL $period)
        GROUP BY ts_bucket
        ORDER BY ts_bucket ASC
    ");
}

function getTopTalkers(int $limit = 10): array {
    return dbQuery("
        SELECT src_ip, SUM(bytes) as total_bytes, SUM(packets) as total_packets
        FROM netflow_summary
        WHERE ts_bucket > DATE_SUB(NOW(), INTERVAL 1 HOUR)
        GROUP BY src_ip
        ORDER BY total_bytes DESC
        LIMIT ?
    ", [$limit]);
}

// ============ Chart Data Functions ============

function getTrafficChartData(int $deviceId = null, string $period = '1 HOUR'): array {
    $where = "ts > DATE_SUB(NOW(), INTERVAL $period)";
    $params = [];

    if ($deviceId) {
        $where .= " AND device_id = ?";
        $params[] = $deviceId;
    }

    return dbQuery("
        SELECT
            DATE_FORMAT(ts, '%Y-%m-%d %H:%i') as time,
            SUM(in_octets) as bytes_in,
            SUM(out_octets) as bytes_out
        FROM snmp_metrics
        WHERE $where
        GROUP BY time
        ORDER BY time ASC
    ", $params);
}

function getAlertsChartData(string $period = '7 DAY'): array {
    return dbQuery("
        SELECT
            DATE(ts) as date,
            severity,
            COUNT(*) as count
        FROM anomaly_alerts
        WHERE ts > DATE_SUB(NOW(), INTERVAL $period)
        GROUP BY date, severity
        ORDER BY date ASC
    ");
}

// ============ Helper Functions ============

function formatBandwidth(float $bps): string {
    if ($bps < 1024) {
        return number_format($bps, 0) . ' B/s';
    } elseif ($bps < 1024 * 1024) {
        return number_format($bps / 1024, 1) . ' KB/s';
    } elseif ($bps < 1024 * 1024 * 1024) {
        return number_format($bps / (1024 * 1024), 1) . ' MB/s';
    } else {
        return number_format($bps / (1024 * 1024 * 1024), 2) . ' GB/s';
    }
}
