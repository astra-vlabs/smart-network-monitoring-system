"""MySQL Database Helper for Smart Network Monitoring System"""

import os
import mysql.connector
from mysql.connector import pooling
from dotenv import load_dotenv
from contextlib import contextmanager

# Load environment variables
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

# Database configuration
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': int(os.getenv('DB_PORT', 3306)),
    'database': os.getenv('DB_NAME', 'network_monitor'),
    'user': os.getenv('DB_USER', 'root'),
    'password': os.getenv('DB_PASSWORD', ''),
    'charset': 'utf8mb4',
    'collation': 'utf8mb4_unicode_ci',
    'autocommit': True
}

# Connection pool
_pool = None

def get_pool():
    """Get or create connection pool"""
    global _pool
    if _pool is None:
        _pool = pooling.MySQLConnectionPool(
            pool_name="network_monitor_pool",
            pool_size=5,
            **DB_CONFIG
        )
    return _pool

@contextmanager
def get_connection():
    """Context manager for database connections"""
    conn = get_pool().get_connection()
    try:
        yield conn
    finally:
        conn.close()

@contextmanager
def get_cursor(dictionary=True):
    """Context manager for database cursor"""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=dictionary)
        try:
            yield cursor
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            cursor.close()

def execute_query(query, params=None, fetch=True):
    """Execute a query and optionally fetch results"""
    with get_cursor() as cursor:
        cursor.execute(query, params or ())
        if fetch:
            return cursor.fetchall()
        return cursor.lastrowid

def execute_many(query, params_list):
    """Execute a query with multiple parameter sets"""
    with get_cursor() as cursor:
        cursor.executemany(query, params_list)
        return cursor.rowcount

# Device operations
def get_all_devices():
    """Get all devices"""
    return execute_query("SELECT * FROM devices ORDER BY name")

def get_device_by_id(device_id):
    """Get device by ID"""
    result = execute_query("SELECT * FROM devices WHERE id = %s", (device_id,))
    return result[0] if result else None

def get_device_by_ip(ip_address):
    """Get device by IP address"""
    result = execute_query("SELECT * FROM devices WHERE ip_address = %s", (ip_address,))
    return result[0] if result else None

def update_device_status(device_id, status, last_seen=None):
    """Update device status"""
    if last_seen:
        execute_query(
            "UPDATE devices SET status = %s, last_seen = %s WHERE id = %s",
            (status, last_seen, device_id),
            fetch=False
        )
    else:
        execute_query(
            "UPDATE devices SET status = %s WHERE id = %s",
            (status, device_id),
            fetch=False
        )

# SNMP Metrics operations
def insert_snmp_metric(device_id, ts, cpu, ram, ram_total, ram_used,
                       in_octets, out_octets, in_errors, out_errors,
                       in_discards, out_discards, uptime):
    """Insert SNMP metric"""
    query = """
        INSERT INTO snmp_metrics
        (device_id, ts, cpu_usage, ram_usage, ram_total, ram_used,
         in_octets, out_octets, in_errors, out_errors, in_discards, out_discards, uptime)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    return execute_query(query, (device_id, ts, cpu, ram, ram_total, ram_used,
                                  in_octets, out_octets, in_errors, out_errors,
                                  in_discards, out_discards, uptime), fetch=False)

def get_snmp_metrics(device_id, start_time, end_time):
    """Get SNMP metrics for a device within time range"""
    query = """
        SELECT * FROM snmp_metrics
        WHERE device_id = %s AND ts BETWEEN %s AND %s
        ORDER BY ts DESC
    """
    return execute_query(query, (device_id, start_time, end_time))

# Syslog operations
def insert_syslog_event(device_id, ts, severity, facility, hostname,
                        source_ip, message, event_type):
    """Insert syslog event"""
    query = """
        INSERT INTO syslog_events
        (device_id, ts, severity, facility, hostname, source_ip, message, event_type)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """
    return execute_query(query, (device_id, ts, severity, facility, hostname,
                                  source_ip, message, event_type), fetch=False)

def get_syslog_events(device_id=None, start_time=None, end_time=None, limit=100):
    """Get syslog events with optional filters"""
    query = "SELECT * FROM syslog_events WHERE 1=1"
    params = []

    if device_id:
        query += " AND device_id = %s"
        params.append(device_id)
    if start_time:
        query += " AND ts >= %s"
        params.append(start_time)
    if end_time:
        query += " AND ts <= %s"
        params.append(end_time)

    query += f" ORDER BY ts DESC LIMIT {int(limit)}"
    return execute_query(query, params)

# NetFlow operations
def insert_netflow_summary(ts_bucket, src_ip, dst_ip, src_port, dst_port,
                           protocol, bytes_count, packets):
    """Insert or update netflow summary"""
    query = """
        INSERT INTO netflow_summary
        (ts_bucket, src_ip, dst_ip, src_port, dst_port, protocol, bytes, packets)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """
    return execute_query(query, (ts_bucket, src_ip, dst_ip, src_port, dst_port,
                                  protocol, bytes_count, packets), fetch=False)

def get_netflow_summary(start_time, end_time, limit=1000):
    """Get netflow summary within time range"""
    query = """
        SELECT * FROM netflow_summary
        WHERE ts_bucket BETWEEN %s AND %s
        ORDER BY ts_bucket DESC LIMIT %s
    """
    return execute_query(query, (start_time, end_time, limit))

# Anomaly operations
def insert_anomaly_alert(ts, device_id, alert_type, score, severity, title, description):
    """Insert anomaly alert"""
    query = """
        INSERT INTO anomaly_alerts
        (ts, device_id, alert_type, anomaly_score, severity, title, description, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'open')
    """
    return execute_query(query, (ts, device_id, alert_type, score, severity,
                                  title, description), fetch=False)

def get_anomaly_alerts(status=None, severity=None, device_id=None, limit=100):
    """Get anomaly alerts with optional filters"""
    query = "SELECT a.*, d.name as device_name FROM anomaly_alerts a LEFT JOIN devices d ON a.device_id = d.id WHERE 1=1"
    params = []

    if status:
        query += " AND a.status = %s"
        params.append(status)
    if severity:
        query += " AND a.severity = %s"
        params.append(severity)
    if device_id:
        query += " AND a.device_id = %s"
        params.append(device_id)

    query += f" ORDER BY a.ts DESC LIMIT {int(limit)}"
    return execute_query(query, params)

def update_alert_status(alert_id, status, resolved_by=None):
    """Update alert status"""
    if status in ('resolved', 'closed') and resolved_by:
        execute_query(
            "UPDATE anomaly_alerts SET status = %s, resolved_at = NOW(), resolved_by = %s WHERE id = %s",
            (status, resolved_by, alert_id),
            fetch=False
        )
    else:
        execute_query(
            "UPDATE anomaly_alerts SET status = %s WHERE id = %s",
            (status, alert_id),
            fetch=False
        )

# Model operations
def save_model_info(version, model_type, samples, params, file_path):
    """Save model info and set as active"""
    # Deactivate all models first
    execute_query("UPDATE anomaly_models SET is_active = 0", fetch=False)
    # Insert new model
    query = """
        INSERT INTO anomaly_models
        (model_version, model_type, training_samples, params, file_path, is_active)
        VALUES (%s, %s, %s, %s, %s, 1)
    """
    return execute_query(query, (version, model_type, samples, params, file_path), fetch=False)

def get_active_model():
    """Get the active model info"""
    result = execute_query("SELECT * FROM anomaly_models WHERE is_active = 1 LIMIT 1")
    return result[0] if result else None

# Dashboard stats
def get_dashboard_stats():
    """Get dashboard overview statistics"""
    stats = {}

    # Device counts
    result = execute_query("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN status = 'online' THEN 1 ELSE 0 END) as online,
            SUM(CASE WHEN status = 'offline' THEN 1 ELSE 0 END) as offline
        FROM devices
    """)
    stats['devices'] = result[0] if result else {'total': 0, 'online': 0, 'offline': 0}

    # Open alerts
    result = execute_query("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) as critical,
            SUM(CASE WHEN severity = 'high' THEN 1 ELSE 0 END) as high
        FROM anomaly_alerts WHERE status = 'open'
    """)
    stats['alerts'] = result[0] if result else {'total': 0, 'critical': 0, 'high': 0}

    return stats


if __name__ == "__main__":
    # Test connection
    print("Testing database connection...")
    try:
        devices = get_all_devices()
        print(f"Found {len(devices)} devices")
        for d in devices:
            print(f"  - {d['name']} ({d['ip_address']})")
        print("Database connection successful!")
    except Exception as e:
        print(f"Database connection failed: {e}")
