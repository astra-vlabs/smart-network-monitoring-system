<?php
/**
 * Configuration file for Smart Network Monitoring System Dashboard
 */

// Database configuration
define('DB_HOST', 'localhost');
define('DB_PORT', 3306);
define('DB_NAME', 'network_monitor');
define('DB_USER', 'root');
define('DB_PASSWORD', '');

// Session configuration
define('SESSION_NAME', 'network_monitor_session');
define('SESSION_LIFETIME', 3600); // 1 hour

// Dashboard configuration
define('APP_NAME', 'SwatchMonitor');
define('APP_TAGLINE', 'Enterprise Network Monitoring');
define('APP_VERSION', '2.0.0');
define('ITEMS_PER_PAGE', 20);

// Timezone
date_default_timezone_set('UTC');

// Error reporting (disable in production)
error_reporting(E_ALL);
ini_set('display_errors', 1);
