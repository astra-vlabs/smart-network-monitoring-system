-- Smart Network Monitoring System Database Schema
-- Run: mysql -u root -p < schema.sql

CREATE DATABASE IF NOT EXISTS network_monitor CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE network_monitor;

-- Devices table (NO SEED DATA - real devices only)
CREATE TABLE IF NOT EXISTS devices (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100),
    ip_address VARCHAR(45) NOT NULL UNIQUE,
    device_type ENUM('router', 'switch', 'firewall', 'server', 'access_point', 'other') DEFAULT 'other',
    location VARCHAR(255),
    snmp_community VARCHAR(100) DEFAULT 'public',
    snmp_version ENUM('v1', 'v2c', 'v3') DEFAULT 'v2c',
    snmp_port INT DEFAULT 161,
    syslog_enabled TINYINT(1) DEFAULT 1,
    netflow_enabled TINYINT(1) DEFAULT 1,
    status ENUM('pending', 'verified', 'online', 'offline', 'disabled') NOT NULL DEFAULT 'pending',
    discovery_source VARCHAR(32) NULL,
    sys_name VARCHAR(255) NULL,
    sys_descr TEXT NULL,
    last_seen DATETIME NULL,
    last_error TEXT NULL,
    verified_at DATETIME NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_status (status),
    INDEX idx_ip (ip_address)
) ENGINE=InnoDB;

-- SNMP Metrics table (aggregated per minute)
CREATE TABLE IF NOT EXISTS snmp_metrics (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    device_id INT NOT NULL,
    ts DATETIME NOT NULL,
    cpu_usage FLOAT,
    ram_usage FLOAT,
    ram_total BIGINT,
    ram_used BIGINT,
    in_octets BIGINT,
    out_octets BIGINT,
    in_errors INT,
    out_errors INT,
    in_discards INT,
    out_discards INT,
    uptime BIGINT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE,
    INDEX idx_device_ts (device_id, ts),
    INDEX idx_ts (ts)
) ENGINE=InnoDB;

-- Syslog Events table
CREATE TABLE IF NOT EXISTS syslog_events (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    device_id INT,
    ts DATETIME NOT NULL,
    severity TINYINT NOT NULL,
    facility TINYINT,
    hostname VARCHAR(255),
    source_ip VARCHAR(45),
    message TEXT,
    event_type ENUM('LINK_DOWN', 'LINK_UP', 'AUTH_FAIL', 'CONFIG_CHANGE', 'FIREWALL_DENY', 'GENERAL') DEFAULT 'GENERAL',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE SET NULL,
    INDEX idx_device_ts (device_id, ts),
    INDEX idx_ts (ts),
    INDEX idx_severity (severity),
    INDEX idx_event_type (event_type)
) ENGINE=InnoDB;

-- NetFlow Summary table (aggregated per minute bucket)
CREATE TABLE IF NOT EXISTS netflow_summary (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    ts_bucket DATETIME NOT NULL,
    src_ip VARCHAR(45) NOT NULL,
    dst_ip VARCHAR(45) NOT NULL,
    src_port INT,
    dst_port INT,
    protocol TINYINT,
    bytes BIGINT DEFAULT 0,
    packets BIGINT DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_ts_bucket (ts_bucket),
    INDEX idx_src_ip (src_ip),
    INDEX idx_dst_ip (dst_ip),
    INDEX idx_dst_port (dst_port),
    INDEX idx_protocol (protocol)
) ENGINE=InnoDB;

-- Anomaly Models table (model versioning)
CREATE TABLE IF NOT EXISTS anomaly_models (
    id INT AUTO_INCREMENT PRIMARY KEY,
    model_version VARCHAR(50) NOT NULL,
    model_type VARCHAR(50) DEFAULT 'IsolationForest',
    trained_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    training_samples INT,
    params JSON,
    file_path VARCHAR(255),
    is_active TINYINT(1) DEFAULT 0,
    notes TEXT,
    INDEX idx_active (is_active),
    INDEX idx_version (model_version)
) ENGINE=InnoDB;

-- Anomaly Alerts table
CREATE TABLE IF NOT EXISTS anomaly_alerts (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    ts DATETIME NOT NULL,
    device_id INT,
    alert_type VARCHAR(100) NOT NULL,
    category ENUM('availability','performance','security','system') NULL,
    anomaly_score FLOAT,
    severity ENUM('low', 'medium', 'high', 'critical') DEFAULT 'medium',
    title VARCHAR(255) NOT NULL,
    description TEXT,
    status ENUM('open', 'acknowledged', 'resolved', 'closed') DEFAULT 'open',
    resolved_at DATETIME,
    resolved_by VARCHAR(100),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE SET NULL,
    INDEX idx_ts (ts),
    INDEX idx_device (device_id),
    INDEX idx_severity (severity),
    INDEX idx_status (status)
) ENGINE=InnoDB;

-- Actions Audit table
CREATE TABLE IF NOT EXISTS actions_audit (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    ts DATETIME DEFAULT CURRENT_TIMESTAMP,
    action_type VARCHAR(100) NOT NULL,
    actor VARCHAR(100),
    target_type VARCHAR(50),
    target_id INT,
    details JSON,
    result ENUM('success', 'failure', 'pending') DEFAULT 'success',
    related_alert_id BIGINT,
    FOREIGN KEY (related_alert_id) REFERENCES anomaly_alerts(id) ON DELETE SET NULL,
    INDEX idx_ts (ts),
    INDEX idx_action (action_type)
) ENGINE=InnoDB;

-- Users table for dashboard auth
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    email VARCHAR(255),
    role ENUM('admin', 'operator', 'viewer') DEFAULT 'viewer',
    last_login DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Insert default admin user only (password: admin123)
INSERT INTO users (username, password_hash, role) VALUES
('admin', '$2y$10$k92h4stYXabXudM07OWetOrMblLqQ0wqdbfanyakfBXiFOVUHERi.', 'admin')
ON DUPLICATE KEY UPDATE username=username;

-- NO DEVICE SEED DATA
-- Devices must be added via:
-- 1. Manual registration through dashboard (/devices/add)
-- 2. Network discovery (creates pending candidates)
-- All devices require SNMP verification before becoming 'verified' or 'online'
