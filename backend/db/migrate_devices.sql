-- Migration: Update devices table for new status workflow
-- Run: mysql -u root network_monitor < migrate_devices.sql

-- Add new columns if they don't exist
ALTER TABLE devices
    MODIFY COLUMN name VARCHAR(100) NULL,
    MODIFY COLUMN status ENUM('pending', 'verified', 'online', 'offline', 'disabled') NOT NULL DEFAULT 'pending';

-- Add new columns (ignore errors if they already exist)
ALTER TABLE devices ADD COLUMN IF NOT EXISTS discovery_source VARCHAR(32) NULL;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS sys_name VARCHAR(255) NULL;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS sys_descr TEXT NULL;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS last_error TEXT NULL;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS verified_at DATETIME NULL;

-- Delete all existing dummy/seed devices
DELETE FROM devices;

-- Reset auto increment
ALTER TABLE devices AUTO_INCREMENT = 1;

-- Confirm empty
SELECT 'Devices table cleared. Add real devices via dashboard or discovery.' AS message;
SELECT COUNT(*) AS device_count FROM devices;
