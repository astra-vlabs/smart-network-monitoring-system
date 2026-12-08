-- phpMyAdmin SQL Dump
-- version 5.2.1
-- https://www.phpmyadmin.net/
--
-- Host: localhost
-- Generation Time: Jun 03, 2026 at 10:34 AM
-- Server version: 10.4.32-MariaDB
-- PHP Version: 8.0.30

SET SQL_MODE = "NO_AUTO_VALUE_ON_ZERO";
START TRANSACTION;
SET time_zone = "+00:00";


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;

--
-- Database: `network_monitor`
--

-- --------------------------------------------------------

--
-- Table structure for table `actions_audit`
--

CREATE TABLE `actions_audit` (
  `id` bigint(20) NOT NULL,
  `ts` datetime DEFAULT current_timestamp(),
  `action_type` varchar(100) NOT NULL,
  `actor` varchar(100) DEFAULT NULL,
  `target_type` varchar(50) DEFAULT NULL,
  `target_id` int(11) DEFAULT NULL,
  `details` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL CHECK (json_valid(`details`)),
  `result` enum('success','failure','pending') DEFAULT 'success',
  `related_alert_id` bigint(20) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- --------------------------------------------------------

--
-- Table structure for table `anomaly_alerts`
--

CREATE TABLE `anomaly_alerts` (
  `id` bigint(20) NOT NULL,
  `ts` datetime NOT NULL,
  `device_id` int(11) DEFAULT NULL,
  `alert_type` varchar(100) NOT NULL,
  `category` enum('availability','performance','security','system') DEFAULT NULL,
  `anomaly_score` float DEFAULT NULL,
  `severity` enum('low','medium','high','critical') DEFAULT 'medium',
  `title` varchar(255) NOT NULL,
  `description` text DEFAULT NULL,
  `status` enum('open','acknowledged','resolved','closed') DEFAULT 'open',
  `resolved_at` datetime DEFAULT NULL,
  `resolved_by` varchar(100) DEFAULT NULL,
  `created_at` datetime DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- --------------------------------------------------------

--
-- Table structure for table `anomaly_models`
--

CREATE TABLE `anomaly_models` (
  `id` int(11) NOT NULL,
  `model_version` varchar(50) NOT NULL,
  `model_type` varchar(50) DEFAULT 'IsolationForest',
  `trained_at` datetime DEFAULT current_timestamp(),
  `training_samples` int(11) DEFAULT NULL,
  `params` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL CHECK (json_valid(`params`)),
  `file_path` varchar(255) DEFAULT NULL,
  `is_active` tinyint(1) DEFAULT 0,
  `notes` text DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- --------------------------------------------------------

--
-- Table structure for table `devices`
--

CREATE TABLE `devices` (
  `id` int(11) NOT NULL,
  `name` varchar(100) DEFAULT NULL,
  `ip_address` varchar(45) NOT NULL,
  `device_type` enum('router','switch','firewall','server','access_point','other') DEFAULT 'other',
  `location` varchar(255) DEFAULT NULL,
  `snmp_community` varchar(100) DEFAULT 'public',
  `snmp_version` enum('v1','v2c','v3') DEFAULT 'v2c',
  `snmp_port` int(11) DEFAULT 161,
  `syslog_enabled` tinyint(1) DEFAULT 1,
  `netflow_enabled` tinyint(1) DEFAULT 1,
  `status` enum('pending','verified','online','offline','disabled') NOT NULL DEFAULT 'pending',
  `discovery_source` varchar(32) DEFAULT NULL,
  `sys_name` varchar(255) DEFAULT NULL,
  `sys_descr` text DEFAULT NULL,
  `last_seen` datetime DEFAULT NULL,
  `last_error` text DEFAULT NULL,
  `verified_at` datetime DEFAULT NULL,
  `created_at` datetime DEFAULT current_timestamp(),
  `updated_at` datetime DEFAULT current_timestamp() ON UPDATE current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- --------------------------------------------------------

--
-- Table structure for table `netflow_summary`
--

CREATE TABLE `netflow_summary` (
  `id` bigint(20) NOT NULL,
  `ts_bucket` datetime NOT NULL,
  `src_ip` varchar(45) NOT NULL,
  `dst_ip` varchar(45) NOT NULL,
  `src_port` int(11) DEFAULT NULL,
  `dst_port` int(11) DEFAULT NULL,
  `protocol` tinyint(4) DEFAULT NULL,
  `bytes` bigint(20) DEFAULT 0,
  `packets` bigint(20) DEFAULT 0,
  `created_at` datetime DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- --------------------------------------------------------

--
-- Table structure for table `snmp_metrics`
--

CREATE TABLE `snmp_metrics` (
  `id` bigint(20) NOT NULL,
  `device_id` int(11) NOT NULL,
  `ts` datetime NOT NULL,
  `cpu_usage` float DEFAULT NULL,
  `ram_usage` float DEFAULT NULL,
  `ram_total` bigint(20) DEFAULT NULL,
  `ram_used` bigint(20) DEFAULT NULL,
  `in_octets` bigint(20) DEFAULT NULL,
  `out_octets` bigint(20) DEFAULT NULL,
  `in_errors` int(11) DEFAULT NULL,
  `out_errors` int(11) DEFAULT NULL,
  `in_discards` int(11) DEFAULT NULL,
  `out_discards` int(11) DEFAULT NULL,
  `uptime` bigint(20) DEFAULT NULL,
  `created_at` datetime DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- --------------------------------------------------------

--
-- Table structure for table `syslog_events`
--

CREATE TABLE `syslog_events` (
  `id` bigint(20) NOT NULL,
  `device_id` int(11) DEFAULT NULL,
  `ts` datetime NOT NULL,
  `severity` tinyint(4) NOT NULL,
  `facility` tinyint(4) DEFAULT NULL,
  `hostname` varchar(255) DEFAULT NULL,
  `source_ip` varchar(45) DEFAULT NULL,
  `message` text DEFAULT NULL,
  `event_type` enum('LINK_DOWN','LINK_UP','AUTH_FAIL','CONFIG_CHANGE','FIREWALL_DENY','GENERAL') DEFAULT 'GENERAL',
  `created_at` datetime DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- --------------------------------------------------------

--
-- Table structure for table `users`
--

CREATE TABLE `users` (
  `id` int(11) NOT NULL,
  `username` varchar(50) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `email` varchar(255) DEFAULT NULL,
  `role` enum('admin','operator','viewer') DEFAULT 'viewer',
  `last_login` datetime DEFAULT NULL,
  `created_at` datetime DEFAULT current_timestamp(),
  `updated_at` datetime DEFAULT current_timestamp() ON UPDATE current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

--
-- Dumping data for table `users`
--

INSERT INTO `users` (`id`, `username`, `password_hash`, `email`, `role`, `last_login`, `created_at`, `updated_at`) VALUES
(1, 'admin', '$2y$10$k92h4stYXabXudM07OWetOrMblLqQ0wqdbfanyakfBXiFOVUHERi.', NULL, 'admin', '2026-06-03 10:32:15', '2026-06-03 10:31:54', '2026-06-03 10:32:15');

--
-- Indexes for dumped tables
--

--
-- Indexes for table `actions_audit`
--
ALTER TABLE `actions_audit`
  ADD PRIMARY KEY (`id`),
  ADD KEY `related_alert_id` (`related_alert_id`),
  ADD KEY `idx_ts` (`ts`),
  ADD KEY `idx_action` (`action_type`);

--
-- Indexes for table `anomaly_alerts`
--
ALTER TABLE `anomaly_alerts`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_ts` (`ts`),
  ADD KEY `idx_device` (`device_id`),
  ADD KEY `idx_severity` (`severity`),
  ADD KEY `idx_status` (`status`);

--
-- Indexes for table `anomaly_models`
--
ALTER TABLE `anomaly_models`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_active` (`is_active`),
  ADD KEY `idx_version` (`model_version`);

--
-- Indexes for table `devices`
--
ALTER TABLE `devices`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `ip_address` (`ip_address`),
  ADD KEY `idx_status` (`status`),
  ADD KEY `idx_ip` (`ip_address`);

--
-- Indexes for table `netflow_summary`
--
ALTER TABLE `netflow_summary`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_ts_bucket` (`ts_bucket`),
  ADD KEY `idx_src_ip` (`src_ip`),
  ADD KEY `idx_dst_ip` (`dst_ip`),
  ADD KEY `idx_dst_port` (`dst_port`),
  ADD KEY `idx_protocol` (`protocol`);

--
-- Indexes for table `snmp_metrics`
--
ALTER TABLE `snmp_metrics`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_device_ts` (`device_id`,`ts`),
  ADD KEY `idx_ts` (`ts`);

--
-- Indexes for table `syslog_events`
--
ALTER TABLE `syslog_events`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_device_ts` (`device_id`,`ts`),
  ADD KEY `idx_ts` (`ts`),
  ADD KEY `idx_severity` (`severity`),
  ADD KEY `idx_event_type` (`event_type`);

--
-- Indexes for table `users`
--
ALTER TABLE `users`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `username` (`username`);

--
-- AUTO_INCREMENT for dumped tables
--

--
-- AUTO_INCREMENT for table `actions_audit`
--
ALTER TABLE `actions_audit`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `anomaly_alerts`
--
ALTER TABLE `anomaly_alerts`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `anomaly_models`
--
ALTER TABLE `anomaly_models`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `devices`
--
ALTER TABLE `devices`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `netflow_summary`
--
ALTER TABLE `netflow_summary`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `snmp_metrics`
--
ALTER TABLE `snmp_metrics`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `syslog_events`
--
ALTER TABLE `syslog_events`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `users`
--
ALTER TABLE `users`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=2;

--
-- Constraints for dumped tables
--

--
-- Constraints for table `actions_audit`
--
ALTER TABLE `actions_audit`
  ADD CONSTRAINT `actions_audit_ibfk_1` FOREIGN KEY (`related_alert_id`) REFERENCES `anomaly_alerts` (`id`) ON DELETE SET NULL;

--
-- Constraints for table `anomaly_alerts`
--
ALTER TABLE `anomaly_alerts`
  ADD CONSTRAINT `anomaly_alerts_ibfk_1` FOREIGN KEY (`device_id`) REFERENCES `devices` (`id`) ON DELETE SET NULL;

--
-- Constraints for table `snmp_metrics`
--
ALTER TABLE `snmp_metrics`
  ADD CONSTRAINT `snmp_metrics_ibfk_1` FOREIGN KEY (`device_id`) REFERENCES `devices` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `syslog_events`
--
ALTER TABLE `syslog_events`
  ADD CONSTRAINT `syslog_events_ibfk_1` FOREIGN KEY (`device_id`) REFERENCES `devices` (`id`) ON DELETE SET NULL;
COMMIT;

/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
